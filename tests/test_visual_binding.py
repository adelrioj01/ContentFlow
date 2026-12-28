import hashlib
import json
import os
import tempfile
import unittest
import struct
import zlib
from pathlib import Path
from unittest.mock import patch

from contentflow.drafts import GroundableVisualPlanDraft, assemble_visual, narration_beats
from contentflow.channels import load_channel, resolve_brief
from contentflow.models import VideoPlan, Scene, StoryLayer
from contentflow.media import render
from contentflow.visual_binding import VerifiedCatalog, bind_plan, spoken_labels, grounded_count, repeated_installment, PROFILE_IMAGE_SIZES

ROOT=Path(__file__).resolve().parents[1]


def fixture_png(width: int, height: int) -> bytes:
    # Real, transparent test PNG encoded from simple fixture pixels; no
    # external dependency or protected source asset needed for offline tests.
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,6,0,0,0))+
            chunk(b"IDAT",zlib.compress(bytes((width*4+1)*height),level=1))+chunk(b"IEND",b""))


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
               "jonatan-frente":"character","jonatan-perfil":"character","don-eustaquio-frente":"character","pose-pizarra-frente":"pose",
               "pose-verbena-jonatan-pide-numero":"pose","pose-verbena-jonatan-sobresalto":"pose"}
        for ident,kind in kinds.items():
            width,height=PROFILE_IMAGE_SIZES[ident]
            raw=fixture_png(width,height)
            relative=f"channel-assets/wait-why/{ident}.png"
            (src/f"{ident}.png").write_bytes(raw)
            dest=public/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
            entries.append({"id":ident,"kind":kind,"purpose":"local_preview","source":f"{ident}.png","public_path":relative,
                            "bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"width":width,"height":height,"format":"PNG",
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

    def test_binding_preserves_approved_narration_and_marks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, src, public = self.catalog_fixture(Path(tmp))
            data = fixture_plan(voiceover="jobs/take/voice.mp3").model_dump()
            for scene in data["scenes"]:
                scene["wordTimings"] = [
                    {"word": word, "start": index / 4, "end": (index + 1) / 4}
                    for index, word in enumerate(scene["caption"].split())
                ]
            source = VideoPlan.model_validate(data)
            bound, report = bind_plan(source, VerifiedCatalog(path, src, public, "wait-why"), preserve_narration=True)
            self.assertEqual(source.voiceover, bound.voiceover)
            self.assertEqual(report["graphic_reveals"], "approved word marks")
            for original, result in zip(source.scenes, bound.scenes):
                self.assertEqual(original.wordTimings, result.wordTimings)
                self.assertEqual(original.durationSeconds, result.durationSeconds)
                self.assertTrue(result.image and result.layers)

    def test_changed_original_or_preview_rejected(self):
        for which in ("source","public"):
            with self.subTest(which=which),tempfile.TemporaryDirectory() as tmp:
                path,src,public=self.catalog_fixture(Path(tmp))
                target=src/"salon-v1.png" if which=="source" else public/"channel-assets/wait-why/salon-v1.png"
                target.write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError,"Missing or changed"):
                    bind_plan(fixture_plan(),VerifiedCatalog(path,src,public,"wait-why"))

    def test_geometry_and_png_headers_remain_verified_even_with_updated_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            manifest=json.loads(path.read_text(encoding="utf-8"))
            manifest["assets"][0]["width"]+=1
            path.write_text(json.dumps(manifest),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Geometry calibration dimensions changed"):
                bind_plan(fixture_plan(),VerifiedCatalog(path,src,public,"wait-why"))
            entry=manifest["assets"][0];entry["width"]-=1
            raw=b"invalid png, intentionally matching the manifest hash"
            (src/entry["source"]).write_bytes(raw)
            (public/entry["public_path"]).write_bytes(raw)
            entry.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
            path.write_text(json.dumps(manifest),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"Invalid PNG header"):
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
                         [("Per purchase","60"),("Per installment","20"),("Total","180")])
        self.assertEqual([x.revealAtWord for x in labels],[5,9,16])
        self.assertEqual(spoken_labels("A tempting offer."),[])

    def test_explicit_currencies_and_punctuation_are_preserved(self):
        labels=spoken_labels("Pay $20 per installment and sixty dollars per purchase. The full total is 180.")
        self.assertEqual([(x.value,x.revealAtWord) for x in labels],[("$20",4),("$60",9),("180",14)])
        self.assertEqual(spoken_labels("The full total is -20."),[])

    def test_explicit_arithmetic_joins_adjacent_beats_without_inventing_totals(self):
        previous="twenty per installment is still twenty, every time. So if you have three purchases on that"
        caption="plan, that is sixty per month in total. And over the full example, sixty per purchase"
        self.assertEqual([(x.label,x.value,x.revealAtWord) for x in spoken_labels(caption,previous)],
                         [("Monthly sum","20 + 20 + 20 = 60",6),("Per purchase","60",16)])
        next_caption="times three purchases makes one hundred eighty altogether."
        self.assertEqual(spoken_labels(next_caption,caption)[0].value,"3 × 60 = 180")
        self.assertEqual(spoken_labels(next_caption,caption)[0].revealAtWord,8)
        self.assertEqual(spoken_labels("Three twenty-unit chunks stack into seventy."),[])
        self.assertEqual(spoken_labels("The total is 900.","Each purchase costs ten.")[0].value,"900")
        self.assertEqual(spoken_labels("Three $20 payments stack into 60."),[])
        contradictory=previous.replace("still twenty","still forty")
        self.assertNotIn("Monthly sum",[g.label for g in spoken_labels(caption,contradictory)])
        self.assertFalse(repeated_installment(contradictory))

    def test_count_is_not_inferred_from_future_scenes(self):
        self.assertEqual(grounded_count("A payment looks tiny."),(1,None))
        self.assertEqual(grounded_count("There are three cheap things."),(3,5))
        self.assertEqual(grounded_count("The next month.","There are three cheap things."),(3,None))
        self.assertEqual(grounded_count("Now two purchases.","Three purchases before."),(2,3))
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            captions=["A payment looks tiny.","Three purchases of sixty each."]
            plan=VideoPlan.model_validate({"headline":"Story","narration":" ".join(captions),"scenes":[
                {"title":"Phone","body":"Future: three notifications","caption":captions[0],"durationSeconds":4,"layout":"story"},
                {"title":"Products","body":"Three things","caption":captions[1],"durationSeconds":4,"layout":"story"}]})
            bound,_=bind_plan(plan,VerifiedCatalog(path,src,public,"wait-why"))
            self.assertEqual(bound.scenes[0].graphic.count,1)
            self.assertEqual(bound.scenes[0].layers[0].presentation,"portrait")

    def test_product_stage_contact_points_and_paint_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            bound,report=bind_plan(fixture_plan(),VerifiedCatalog(path,src,public,"wait-why"))
            layers=bound.scenes[0].layers
            johnny,prof,table,products=layers
            self.assertTrue(table.image.endswith("mesa-v1.png"))
            self.assertTrue(products.image.endswith("productos-v1.png"))
            self.assertAlmostEqual(johnny.y+johnny.contactShadow*johnny.height,.68)
            self.assertAlmostEqual(prof.y+prof.contactShadow*prof.height,.68)
            self.assertAlmostEqual(table.y+table.contactShadow*table.height,.75)
            self.assertAlmostEqual(products.y+products.contactShadow*products.height,table.y+.30*table.height)
            self.assertEqual(products.revealAtWord,2)
            self.assertEqual(report["composition_profile"],"wait-why-stage-v2")

    def test_product_sheet_not_used_for_other_multiplicity(self):
        source=fixture_plan()
        source=source.model_copy(update={"narration":"Two purchases. No fees.","scenes":[
            source.scenes[0].model_copy(update={"caption":"Two purchases."}),source.scenes[1]]})
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            bound,_=bind_plan(source,VerifiedCatalog(path,src,public,"wait-why"))
            self.assertFalse(any(l.image.endswith("productos-v1.png") for l in bound.scenes[0].layers))

    def test_stack_repeats_amount_only_when_spoken_and_payoff_bricks(self):
        captions=["Twenty per installment is still twenty, every time. Three purchases.","Three little bricks land on the same month."]
        plan=VideoPlan.model_validate({"headline":"Story","narration":" ".join(captions),"scenes":[
            {"title":"Three Identical Payments Drop","body":"$999","caption":captions[0],"durationSeconds":4,"layout":"story"},
            {"title":"Bricks Land","body":"$999","caption":captions[1],"durationSeconds":4,"layout":"story"}]})
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            bound,_=bind_plan(plan,VerifiedCatalog(path,src,public,"wait-why"))
            first,last=bound.scenes
            self.assertEqual(first.graphic.kind,"stack")
            self.assertEqual(first.graphic.countRevealAtWord,10)
            self.assertEqual(first.graphic.labels[0].value,"20")
            self.assertEqual(last.graphic.kind,"bricks")
            self.assertEqual(last.graphic.countRevealAtWord,3)
            self.assertFalse(last.graphic.labels)

    def test_total_and_conversation_have_distinct_verified_framing(self):
        captions=["Professor Eustace explains the bill.","The full total is 180.","Johnny understands."]
        plan=VideoPlan.model_validate({"headline":"Story","narration":" ".join(captions),"scenes":[
            {"title":title,"body":"Story","caption":caption,"durationSeconds":3,"layout":"story"}
            for title,caption in zip(["Conversation","Full total","Payoff"],captions)]})
        with tempfile.TemporaryDirectory() as tmp:
            path,src,public=self.catalog_fixture(Path(tmp))
            bound,_=bind_plan(plan,VerifiedCatalog(path,src,public,"wait-why"))
            self.assertTrue(bound.scenes[0].layers[0].image.endswith("jonatan-perfil.png"))
            self.assertEqual([x.presentation for x in bound.scenes[1].layers],["portrait","portrait"])
            self.assertTrue(bound.scenes[1].layers[1].image.endswith("pose-pizarra-frente.png"))

    def test_visual_cue_contract_rejects_out_of_range(self):
        base={"title":"Story","body":"Explanation","caption":"Two words.","durationSeconds":4,"layout":"story"}
        with self.assertRaisesRegex(ValueError,"existing caption word"):
            Scene.model_validate(base|{"graphic":{"kind":"ledger","x":0,"y":0,"width":1,"height":.3,
                "labels":[{"label":"Total","value":"20","revealAtWord":3}]}})
        with self.assertRaisesRegex(ValueError,"existing caption word"):
            Scene.model_validate(base|{"layers":[{"image":"story.png","x":0,"y":0,"width":1,"height":.3,"revealAtWord":3}]})
        with self.assertRaisesRegex(ValueError,"grounded stage object"):
            StoryLayer(image="story.png",x=0,y=0,width=1,height=.3,presentation="portrait",contactShadow=0)
        # Legacy graphics without cues still parse.
        old=Scene.model_validate(base|{"graphic":{"kind":"ledger","x":0,"y":0,"width":1,"height":.3,"labels":[{"label":"Total","value":"20"}]}})
        self.assertIsNone(old.graphic.labels[0].revealAtWord)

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
