"""Deterministic Wait Why visual binding against the real, hash-checked catalog.

No API calls, no publication and no voice generation. A binding is a technically
renderable preview, not a passed editorial gate.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Literal
from pydantic import Field

from .assets import resolve_inside, sha256_file
from .models import Contract, NonEmpty, StoryLayer, StoryGraphic, GraphicLabel, VideoPlan, VisualTemplate, FollowCta

TEMPLATES = {
    "phone": "Johnny close-up and a discrete payment/notification graphic",
    "products": "Original three example products on the living-room table",
    "receipts": "Receipts accumulating on the table; Johnny reacts",
    "conversation": "Johnny and Professor Eustace in a two-shot",
    "calendar": "Calendar card with incremental payment blocks",
    "ledger": "Large readable numeric comparison and Professor Eustace",
    "reaction": "Johnny reaction, with a receipt graphic when grounded",
    "payoff": "Two characters and a clear visual consequence; CTA safe space",
}

class LayerBinding(Contract):
    asset_id: NonEmpty
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)
    endX: float | None = Field(default=None, ge=0, le=1)
    endY: float | None = Field(default=None, ge=0, le=1)

class ShotBinding(Contract):
    scene_index: int = Field(ge=1)
    template: VisualTemplate
    selected_by: Literal["planner", "deterministic"]
    background_id: NonEmpty
    layers: list[LayerBinding]
    graphic: StoryGraphic | None = None
    caption_y: float = Field(ge=.75, le=.84)


class VerifiedCatalog:
    def __init__(self, path: Path, source: Path, public: Path, channel: str):
        self.payload = path.read_bytes()
        manifest = json.loads(self.payload)
        if manifest["schema_version"] != "1.0" or manifest["channel_id"] != channel:
            raise ValueError("Wrong inventory or channel.")
        entries = manifest["assets"]
        if len({x["id"] for x in entries}) != len(entries):
            raise ValueError("Duplicate catalog asset IDs.")
        self.entries = {x["id"]: x for x in entries}
        self.channel, self.source, self.public = channel, source, public
        self.verified = {}

    def image(self, asset_id: str, kinds: set[str]) -> str:
        entry = self.entries.get(asset_id)
        if not entry or entry["purpose"] != "local_preview" or entry["kind"] not in kinds:
            raise ValueError(f"Unknown, unsafe or incompatible visual asset ID: {asset_id}")
        relative = entry["public_path"]
        if not relative.startswith(f"channel-assets/{self.channel}/"):
            raise ValueError("Asset namespace does not match the channel.")
        if asset_id not in self.verified:
            if not isinstance(entry.get("width"), int) or not isinstance(entry.get("height"), int) or min(entry["width"], entry["height"]) <= 0:
                raise ValueError("Image dimensions are missing or invalid.")
            if entry.get("format") != "PNG":
                raise ValueError("Only verified PNG visuals are supported by this binder.")
            for root, name in ((self.source, entry["source"]), (self.public, relative)):
                path = resolve_inside(root, name)
                if not path.is_file() or path.stat().st_size != entry["bytes"] or sha256_file(path) != entry["sha256"]:
                    raise ValueError(f"Missing or changed catalog asset: {asset_id}")
            self.verified[asset_id] = {"id":asset_id,"sha256":entry["sha256"],"public_path":relative,"kind":entry["kind"],
                                       "width":entry["width"],"height":entry["height"],"rights_status":entry.get("rights_status","unknown")}
        return relative


# Only derive labels from the exact spoken caption. No copied creative-body
# numbers (which may hallucinate), currency inference, invented totals or claims.
AMOUNT = r"(?:\$\s*)?(?:one hundred (?:and )?eighty|sixty|twenty|eighty|one hundred|\d+(?:\.\d+)?)"
AMOUNT_VALUES = {"twenty":"20","sixty":"60","eighty":"80","one hundred":"100","one hundred eighty":"180","one hundred and eighty":"180"}

def spoken_labels(caption: str) -> list[GraphicLabel]:
    caption = caption.lower()
    patterns = [
        ("Per installment",rf"\b({AMOUNT})\s*(?:paid\s+)?per installment\b"),
        ("Per month",rf"\b({AMOUNT})\s*(?:currency units\s+)?per month\b"),
        ("Per purchase",rf"\b({AMOUNT})\s*per purchase\b"),
        ("Per purchase",rf"\bpurchases of\s+({AMOUNT})\s*(?:currency units\s+)?each\b"),
        ("Total",rf"\b(?:full total is|total is|makes)\s+({AMOUNT})\b"),
        ("Total",rf"\b({AMOUNT})\s+altogether\b"),
    ]
    labels=[]
    seen=set()
    for label,pat in patterns:
        for m in re.finditer(pat,caption):
            raw=m.group(1).strip()
            currency="$" if raw.startswith("$") else ""
            raw=raw.lstrip("$").strip()
            value=currency+AMOUNT_VALUES.get(raw,raw)
            key=(label,value)
            if key not in seen and len(value)<=18:
                labels.append(GraphicLabel(label=label,value=value));seen.add(key)
    # A specific explicitly spoken arithmetic relationship, not general inference.
    if re.search(r"\bthree twenty-unit (?:chunks|payments) stack into sixty\b",caption):
        labels.append(GraphicLabel(label="Monthly sum",value="20 + 20 + 20 = 60"))
    return labels[:3]


def choose_template(title: str, body: str, caption: str, *, final: bool) -> VisualTemplate:
    # Title has highest priority: prose may mention a transition to another shot.
    patterns=[("phone",r"\b(phone|notification|alert|price tag|payment reminder)\b"),
              ("calendar",r"\b(calendar|month square|monthly stack)\b"),
              ("ledger",r"\b(ledger|columns?|total|comparison board|diagram)\b"),
              ("products",r"\b(three buys|purchases|shop|products|sneakers|hoodie|headphones)\b"),
              ("receipts",r"\b(receipts?|slips?|bricks?)\b"),
              ("conversation",r"\b(professor|lesson|conversation|two-shot)\b"),
              ("reaction",r"\b(reaction|wallet|shock|surprise)\b")]
    if final:
        return "payoff"
    for text in (title, body, caption):
        for template, pattern in patterns:
            if re.search(pattern,text,re.I):
                return template
    return "conversation"


def layer(asset_id, x, y, w, h, dx=None, dy=None):
    return LayerBinding(asset_id=asset_id,x=x,y=y,width=w,height=h,endX=dx,endY=dy)


def compose(scene, index: int, total: int, narration: str) -> ShotBinding:
    template=scene.visualTemplate or choose_template(scene.title,scene.body,scene.caption or "",final=index==total)
    labels=spoken_labels(scene.caption or "")
    caption=scene.caption or ""
    # Three cards only when the spoken narrative actually includes three
    # installments/payment/purchases. Never invent a multiplicity.
    count=3 if re.search(r"\bthree\s+(?:small\s+|little\s+|cheap\s+|twenty-unit\s+)?(?:purchases|charges|payments|things|receipts|bricks|chunks)\b",narration,re.I) else 1
    johnny=layer("jonatan-frente",.09,.34,.40,.42)
    prof=layer("don-eustaquio-frente",.53,.34,.39,.42)
    graphic=None
    bg="salon-v1"
    if template=="phone":
        layers=[layer("pose-verbena-jonatan-pide-numero",.02,.29,.55,.47,.04,.29)]
        graphic=StoryGraphic(kind="phone",x=.52,y=.17,width=.42,height=.43,count=count,labels=labels)
    elif template=="products":
        layers=[layer("productos-v1",.10,.22,.80,.19),layer("mesa-v1",.13,.53,.74,.15),
                layer("jonatan-frente",.05,.40,.32,.35),layer("don-eustaquio-frente",.62,.40,.32,.35)]
        if labels: graphic=StoryGraphic(kind="ledger",x=.17,y=.06,width=.66,height=.15,count=1,labels=labels)
    elif template=="receipts":
        layers=[layer("pose-verbena-jonatan-sobresalto",.04,.36,.48,.39,.08,.36),
                layer("mesa-v1",.42,.59,.53,.13)]
        graphic=StoryGraphic(kind="receipts",x=.45,y=.17,width=.49,height=.38,count=count,labels=labels)
    elif template=="conversation":
        layers=[johnny,prof]
        if labels: graphic=StoryGraphic(kind="ledger",x=.15,y=.08,width=.70,height=.22,count=1,labels=labels)
    elif template=="calendar":
        layers=[layer("pose-verbena-jonatan-sobresalto",.05,.41,.38,.35,.08,.41),layer("don-eustaquio-frente",.59,.41,.35,.35)]
        graphic=StoryGraphic(kind="calendar",x=.12,y=.10,width=.76,height=.34,count=count,labels=labels)
    elif template=="ledger":
        layers=[layer("don-eustaquio-frente",.58,.44,.33,.32),layer("jonatan-frente",.06,.44,.33,.32)]
        graphic=StoryGraphic(kind="ledger",x=.10,y=.07,width=.80,height=.35,count=1,labels=labels)
    elif template=="reaction":
        layers=[layer("pose-verbena-jonatan-sobresalto",.16,.22,.68,.53,.18,.22)]
        if labels: graphic=StoryGraphic(kind="ledger",x=.18,y=.07,width=.64,height=.14,count=1,labels=labels)
    else:
        layers=[johnny,prof]
        graphic=StoryGraphic(kind="receipts",x=.20,y=.08,width=.60,height=.25,count=count,labels=labels) if re.search(r"\b(receipt|brick|payment|installment)\w*\b",caption,re.I) else None
    return ShotBinding(scene_index=index,template=template,selected_by="planner" if scene.visualTemplate else "deterministic",
                       background_id=bg,layers=layers,graphic=graphic,caption_y=.81)


def bind_plan(plan: VideoPlan, catalog: VerifiedCatalog) -> tuple[VideoPlan,dict]:
    if catalog.channel!="wait-why" or any(s.layout!="story" for s in plan.scenes):
        raise ValueError("Only Wait Why story plans are supported.")
    if plan.asset_references() or plan.voiceover or plan.music or any(s.graphic or s.wordTimings for s in plan.scenes):
        raise ValueError("Binding requires an unbound, silent creative plan; existing media is never replaced.")
    specs=[];scenes=[]
    for i,scene in enumerate(plan.scenes,1):
        shot=compose(scene,i,len(plan.scenes),plan.narration)
        specs.append(shot)
        background=catalog.image(shot.background_id,{"background"})
        actual=[]
        for item in shot.layers:
            image=catalog.image(item.asset_id,{"character","pose","prop","product_sheet"})
            data=item.model_dump(exclude={"asset_id"},exclude_none=True)
            actual.append(StoryLayer(image=image,**data).model_dump(exclude_none=True))
            if max(item.y,item.endY if item.endY is not None else item.y)+item.height>.77+1e-9:
                raise ValueError("Layer enters the caption safe zone.")
        if shot.graphic and shot.graphic.y+shot.graphic.height>.72:
            raise ValueError("Graphic enters the caption safe zone.")
        scenes.append(scene.model_dump(exclude_none=True)|{"image":background,"layers":actual,"visualTemplate":shot.template,
                        "captionY":shot.caption_y,"captionWords":2,"graphic":shot.graphic.model_dump() if shot.graphic else None})
    data=plan.model_dump(exclude_none=True)|{"scenes":scenes}
    if plan.scenes[-1].durationSeconds>=1.5:
        data["followCta"]=FollowCta(durationSeconds=1.5).model_dump(exclude_none=True)
    bound=VideoPlan.model_validate(data)
    if bound.narration!=plan.narration or [s.caption for s in bound.scenes]!=[s.caption for s in plan.scenes]:
        raise ValueError("Binding changed spoken content.")
    report={"scope":"visual_binding_technical_preview_only","channel_id":catalog.channel,
            "inventory_sha256":hashlib.sha256(catalog.payload).hexdigest(),"scene_count":len(scenes),
            "shots":[s.model_dump(exclude_none=True) for s in specs],"verified_assets":list(catalog.verified.values()),
            "distinct_templates":len({s.template for s in specs}),"generation_requests":0,
            "publication_authorized":False,"editorial_approval_required":True}
    return bound,report
