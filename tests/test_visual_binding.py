import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from contentflow.drafts import GroundableVisualPlanDraft, assemble_visual, narration_beats
from contentflow.channels import load_channel, resolve_brief
from contentflow.models import VideoPlan
from contentflow.media import render
from contentflow.visual_binding import VerifiedCatalog, bind_plan, spoken_labels

ROOT=Path(__file__).resolve().parents[1]


def fixture_plan(**changes):
    return VideoPlan.model_validate({"headline":"Fictional story","narration":"Three purchases of sixty each. No fees.",
        "scenes":[{"title":"Three buys","body":"Unsupported label $999; ignore this.","caption":"Three purchases of sixty each.","durationSeconds":4,"layout":"story","accent":"#123456"},
                  {"title":"Payoff","body":"A reaction.","caption":"No fees.","durationSeconds":3,"layout":"story","accent":"#123456"}],
        **changes})


class VisualBindingTests(unittest.TestCase):
    def catalog_fixture(self, root):
        src=root/"source"; public=root/"public"; src.mkdir();public.mkdir()
        entries=[]
        kinds={"salon-v1":"background","productos-v1":"product_sheet","mesa-v1":"prop",
               "jonatan-frente":"character","don-eustaquio-frente":"character",
               "pose-verbena-jonatan-pide-numero":"pose","pose-verbena-jonatan-sobresalto":"pose"}
        for ident,kind in kinds.items():
            raw=("fixture:"+ident).encode()
            relative=f"channel-assets/wait-why/{ident}.png"
            (src/f"{ident}.png").write_bytes(raw)
            dest=public/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
            entries.append({"id":ident,"kind":kind,"purpose":"local_preview","source":f"{ident}.png","public_path":relative,
                            "bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"width":10,"height":10,"format":"PNG",
                            "rights_status":"pending_review"})
        path=root/"manifest.json"
        path.write_text(json.dumps({"schema_version":"1.0","channel_id":"wait-why","assets":entries}),encoding="utf-8")
        return path,src,public

    def test_exact_words_and_verified_asset_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            source=fixture_plan()
            bound,report=bind_plan(source,VerifiedCatalog(path,src,public,"wait-why"))
            self.assertEqual(source.narration,bound.narration)
            self.assertEqual([x.caption for x in source.scenes],[x.caption for x in bound.scenes])
            self.assertEqual(report["generation_requests"],0)
            self.assertFalse(report["publication_authorized"])
            self.assertTrue(report["editorial_approval_required"])
            self.assertEqual(report["distinct_templates"],2)
            self.assertIsNone(bound.followCta.audio)
            self.assertTrue(all(x.image and x.layers for x in bound.scenes))
            self.assertEqual(bound.scenes[0].graphic.labels[0].value,"60")
            self.assertNotIn("$999",json.dumps([g.model_dump() for g in bound.scenes[0].graphic.labels]))
            self.assertFalse(source.asset_references())

    def test_changed_original_or_preview_rejected(self):
        for which in ("source","public"):
            with self.subTest(which=which),tempfile.TemporaryDirectory() as tmp:
                path,src,public=self.catalog_fixture(Path(tmp))
                target=src/"salon-v1.png" if which=="source" else public/"channel-assets/wait-why/salon-v1.png"
                target.write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError,"Missing or changed"):
                    bind_plan(fixture_plan(),VerifiedCatalog(path,src,public,"wait-why"))

    def test_unknown_reference_and_namespace_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            catalog=VerifiedCatalog(path,src,public,"wait-why")
            with self.assertRaises(ValueError):catalog.image("invented",{"background"})
            with self.assertRaises(ValueError):catalog.image("mesa-v1",{"background"})
            with self.assertRaises(ValueError):VerifiedCatalog(path,src,public,"ainsider")
            raw=json.loads(path.read_text())
            raw["assets"][0]["public_path"]="channel-assets/other/evil.png"
            path.write_text(json.dumps(raw))
            with self.assertRaisesRegex(ValueError,"namespace"):
                bind_plan(fixture_plan(),VerifiedCatalog(path,src,public,"wait-why"))

    def test_existing_media_not_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            plan=fixture_plan(voiceover="voice.mp3")
            with self.assertRaisesRegex(ValueError,"unbound, silent"):
                bind_plan(plan,VerifiedCatalog(path,src,public,"wait-why"))

    def test_literal_labels_never_add_currency(self):
        labels=spoken_labels("Three purchases of sixty each, twenty paid per installment. The full total is one hundred eighty.")
        self.assertEqual([(x.label,x.value) for x in labels],
                         [("Per installment","20"),("Per purchase","60"),("Total","180")])
        self.assertEqual(spoken_labels("A tempting offer."),[])

    @unittest.skipUnless(os.name=="nt","Windows Webpack TEMP compatibility")
    def test_render_uses_job_local_temp_when_windows_path_contains_bang(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root=Path(tmp); exe=root/"remotion.exe";exe.write_bytes(b"fixture")
            props=root/"props.json";props.write_text("{}")
            output=root/"video.mp4";output.write_bytes(b"fixture")
            with patch.dict(os.environ,{"TEMP":str(root/"sandbox!temp")}),patch("contentflow.media.remotion_executable",return_value=exe),patch("contentflow.media.subprocess.run") as proc,patch("contentflow.media.media_duration",return_value=1):
                render(root,props,output)
            env=proc.call_args.kwargs["env"]
            self.assertEqual(env["TEMP"],str((root/"render-tmp").resolve()))
            self.assertNotIn("!",env["TMP"])

    def test_structured_v3_is_preserved_in_plan(self):
        channel=load_channel(ROOT,"wait-why")
        brief=resolve_brief({"topic":"Story","objective":"Explain"},channel)
        narration="Johnny sees a bill and asks why it happened."
        beats=narration_beats(narration,16)
        draft=GroundableVisualPlanDraft.model_validate({"scenes":[{"beatId":b["beatId"],"title":"Phone","body":"Phone notification","durationSeconds":6,"accent":"#123456","visualTemplate":"phone"} for b in beats]})
        plan=assemble_visual(draft,brief,"wait-why","Story",narration,"Follow",max_words=16)
        self.assertEqual(plan.scenes[0].visualTemplate,"phone")
        self.assertEqual(plan.narration,narration)
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            bound,report=bind_plan(plan,VerifiedCatalog(path,src,public,"wait-why"))
            self.assertEqual(report["shots"][0]["selected_by"],"planner")
            self.assertEqual(bound.scenes[0].graphic.kind,"phone")

    def test_silent_sequence_validates_frames_and_encodes_without_audio(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root=Path(tmp); exe=root/"remotion.exe";exe.write_bytes(b"fixture")
            props=root/"props.json";props.write_text(json.dumps(fixture_plan().render_props()),encoding="utf-8")
            output=root/"video.mp4"
            def execute(command, **kwargs):
                if command[0]==str(exe):
                    for i in range(210):
                        (root/"frames"/f"frame-{i:04d}.jpeg").write_bytes(b"fixture")
                else:
                    self.assertEqual(command[0],"ffmpeg")
                    self.assertIn("-an",command)
                    self.assertIn("210",command)
                    output.write_bytes(b"fixture")
            with patch("contentflow.media.remotion_executable",return_value=exe),patch("contentflow.media.subprocess.run",side_effect=execute),patch("contentflow.media.media_duration",return_value=7):
                render(root,props,output,silent_sequence=True)
            self.assertTrue(output.is_file())

    def test_silent_sequence_rejects_audio_before_render(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root=Path(tmp); exe=root/"remotion.exe";exe.write_bytes(b"fixture")
            props=root/"props.json";props.write_text(json.dumps(fixture_plan(music="music.mp3").render_props()),encoding="utf-8")
            with patch("contentflow.media.remotion_executable",return_value=exe),patch("contentflow.media.subprocess.run") as proc:
                with self.assertRaisesRegex(ValueError,"silent previews"):
                    render(root,props,root/"video.mp4",silent_sequence=True)
                proc.assert_not_called()

if __name__=="__main__":unittest.main()
