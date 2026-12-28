import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from contentflow.agentic.contracts import WorkflowConfig
from contentflow.agentic.policy import ExecutionPolicy, ModelRate
from contentflow.agentic.providers import BudgetExceeded, Ledger, OpenAIProvider, TransientProviderError
from contentflow.telemetry import usage_summary

SCHEMA={"title":"Test","type":"object"}
RATE=ModelRate(input_per_million=1,output_per_million=2,price_as_of="fixture")
CHEAP=ModelRate(input_per_million=.1,output_per_million=.2,price_as_of="fixture")


class PolicyTests(unittest.TestCase):
    def make_provider(self, *, cap=None, cache=False, routes=None):
        policy=ExecutionPolicy(role_models=routes or {},rates={"main":RATE,"cheap":CHEAP},
                               max_estimated_usd=cap,cache_responses=cache)
        provider=OpenAIProvider(WorkflowConfig(model="main",execution_policy=policy))
        response=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok":true}'))],
                                 usage=SimpleNamespace(prompt_tokens=100,completion_tokens=50))
        create=Mock(return_value=response)
        provider._client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        return policy,provider,create

    def request(self,ledger,provider,role="script",payload=None,schema=None):
        return ledger.request(role,provider.complete,role,"prompt",payload or {"a":1},schema or SCHEMA)

    def test_role_routing_and_actual_cost_by_model(self):
        policy,provider,create=self.make_provider(routes={"rank":"cheap"})
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/"usage.sqlite",5,policy)
            self.request(ledger,provider,"rank")
            self.request(ledger,provider,"script")
            self.assertEqual([x.kwargs["model"] for x in create.call_args_list],["cheap","main"])
            summary=usage_summary(ledger.rows(),5)
            self.assertAlmostEqual(summary["estimated_cost_usd"],.00022)
            self.assertEqual([(x["role"],x["model"]) for x in summary["by_role_model"]],[("rank","cheap"),("script","main")])
            self.assertEqual(summary["attempted_requests"],2)

    def test_cap_blocks_before_provider_call(self):
        policy,provider,create=self.make_provider(cap=.000001)
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/"usage.sqlite",5,policy)
            with self.assertRaises(BudgetExceeded):self.request(ledger,provider)
            create.assert_not_called()
            self.assertEqual(ledger.rows(),[])

    def test_unknown_usage_retains_reservation_and_blocks_retry_after_restart(self):
        policy,provider,create=self.make_provider(cap=.015)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"usage.sqlite"
            ledger=Ledger(path,5,policy)
            with patch.object(provider,"_invoke",side_effect=TransientProviderError("temporary")),patch("contentflow.agentic.providers.time.sleep"):
                with self.assertRaises(BudgetExceeded):self.request(ledger,provider)
            reopened=Ledger(path,5,policy)
            rows=reopened.rows()
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["status"],"failed")
            self.assertIsNone(rows[0]["estimated_usd"])
            self.assertGreater(rows[0]["reserved_usd"],0)
            with self.assertRaises(BudgetExceeded):self.request(reopened,provider)
            create.assert_not_called()

    def test_cache_exact_repeat_not_billed_and_persists(self):
        policy,provider,create=self.make_provider(cache=True)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"usage.sqlite"
            self.request(Ledger(path,2,policy),provider)
            ledger=Ledger(path,2,policy)
            cached=self.request(ledger,provider)
            self.assertEqual(cached.input_tokens,0)
            self.request(ledger,provider,payload={"a":2})
            self.assertEqual(create.call_count,2)
            result=usage_summary(ledger.rows(),2)
            self.assertEqual(result["cache_hits"],1)
            self.assertEqual(result["attempted_requests"],2)
            self.assertAlmostEqual(result["estimated_cost_usd"],.0004)
            self.assertTrue(result["complete_usage"])
            with self.assertRaises(BudgetExceeded):self.request(ledger,provider,payload={"a":3})
            self.request(ledger,provider) # a cached exact replay remains free
            self.assertEqual(create.call_count,2)

    def test_cache_is_job_local_and_changes_with_schema(self):
        policy,provider,create=self.make_provider(cache=True)
        with tempfile.TemporaryDirectory() as tmp:
            first=Ledger(Path(tmp)/"first.sqlite",5,policy)
            second=Ledger(Path(tmp)/"second.sqlite",5,policy)
            self.request(first,provider)
            self.request(first,provider,schema={"title":"Different","type":"object"})
            self.request(second,provider)
            self.assertEqual(create.call_count,3)

    def test_invalid_json_not_cached(self):
        policy,provider,create=self.make_provider(cache=True)
        create.return_value.choices[0].message.content="not json"
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/"usage.sqlite",5,policy)
            self.request(ledger,provider)
            self.request(ledger,provider)
            self.assertEqual(create.call_count,2)

    def test_contract_invalid_response_is_not_cached(self):
        policy,provider,create=self.make_provider(cache=True)
        def reject(reply):
            raise ValueError("invalid contract")
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/"usage.sqlite",5,policy)
            for _ in range(2):
                ledger.request("script",provider.complete,"script","prompt",{"a":1},SCHEMA,cache_validate=reject)
            self.assertEqual(create.call_count,2)

    def test_policy_rejects_missing_rates_and_guarded_web(self):
        with self.assertRaises(ValueError):
            WorkflowConfig(model="main",execution_policy=ExecutionPolicy(max_estimated_usd=.1))
        with self.assertRaises(ValueError):
            WorkflowConfig(model="main",web_research=True,execution_policy=ExecutionPolicy(max_estimated_usd=.1,rates={"main":RATE}))

    def test_old_ledger_schema_is_migrated_and_unknown_previous_cost_fails_closed(self):
        policy,provider,create=self.make_provider(cap=.1)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"usage.sqlite"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE calls(id INTEGER PRIMARY KEY,role TEXT,status TEXT,input_tokens INTEGER,output_tokens INTEGER,tool_calls INTEGER,elapsed_ms INTEGER,error_type TEXT)")
                db.execute("INSERT INTO calls(role,status) VALUES ('script','started')")
            ledger=Ledger(path,5,policy)
            self.assertIsNone(ledger.rows()[0]["model"])
            with self.assertRaises(BudgetExceeded):self.request(ledger,provider)
            create.assert_not_called()


if __name__=="__main__":unittest.main()
