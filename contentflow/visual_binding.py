"""Deterministic Wait Why visual binding against the real, hash-checked catalog.

No API calls, no publication and no voice generation. A binding is a technically
renderable preview, not a passed editorial gate.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
from decimal import Decimal, InvalidOperation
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

# Geometry constants below were inspected on the verified v1 assets. A
# dimensional change invalidates that calibration even if the manifest has
# been deliberately updated. Same-size artwork changes still need review.
PROFILE_IMAGE_SIZES={
    "salon-v1":(941,1672), "mesa-v1":(1774,887), "productos-v1":(2172,724),
    "jonatan-frente":(384,512), "jonatan-perfil":(384,512), "don-eustaquio-frente":(384,512),
    "pose-verbena-jonatan-pide-numero":(512,512), "pose-verbena-jonatan-sobresalto":(512,512),
    "pose-pizarra-frente":(512,512),
}


def png_dimensions(path: Path) -> tuple[int,int]:
    """Check PNG signature and IHDR dimensions without a new dependency."""
    with path.open("rb") as handle:
        header=handle.read(24)
    if len(header)!=24 or header[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError(f"Invalid PNG header: {path.name}")
    return struct.unpack(">II",header[16:24])

class LayerBinding(Contract):
    asset_id: NonEmpty
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)
    endX: float | None = Field(default=None, ge=0, le=1)
    endY: float | None = Field(default=None, ge=0, le=1)
    presentation: Literal["portrait"] | None = None
    contactShadow: float | None = Field(default=None, ge=0, le=1)
    revealAtWord: int | None = Field(default=None, ge=1)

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
            size=(entry["width"],entry["height"])
            if asset_id in PROFILE_IMAGE_SIZES and size!=PROFILE_IMAGE_SIZES[asset_id]:
                raise ValueError(f"Geometry calibration dimensions changed: {asset_id}")
            for root, name in ((self.source, entry["source"]), (self.public, relative)):
                path = resolve_inside(root, name)
                if not path.is_file() or path.stat().st_size != entry["bytes"] or sha256_file(path) != entry["sha256"]:
                    raise ValueError(f"Missing or changed catalog asset: {asset_id}")
                if png_dimensions(path)!=size:
                    raise ValueError(f"PNG header dimensions do not match inventory: {asset_id}")
            self.verified[asset_id] = {"id":asset_id,"sha256":entry["sha256"],"public_path":relative,"kind":entry["kind"],
                                       "width":entry["width"],"height":entry["height"],"rights_status":entry.get("rights_status","unknown")}
        return relative


# Only derive labels from explicit spoken text. No copied creative-body
# numbers (which may hallucinate), currency inference, invented totals or claims.
# This is deliberately a small English vocabulary, not a financial parser.
AMOUNT = r"(?:\$\s*)?(?:one hundred (?:and )?eighty|one hundred|ninety|eighty|seventy|sixty|fifty|forty|thirty|twenty|ten|five|\d+(?:\.\d+)?)(?:\s+dollars?)?"
AMOUNT_VALUES = {"twenty":"20","sixty":"60","eighty":"80","one hundred":"100","one hundred eighty":"180","one hundred and eighty":"180"}
AMOUNT_VALUES.update({"five":"5","ten":"10","thirty":"30","forty":"40","fifty":"50","seventy":"70","ninety":"90"})


def display_amount(raw: str) -> str:
    raw=raw.strip().lower()
    currency="$" if raw.startswith("$") or re.search(r"\sdollars?$",raw) else ""
    raw=re.sub(r"\sdollars?$","",raw.lstrip("$").strip())
    return currency+AMOUNT_VALUES.get(raw,raw)


def cue_word(text: str, end: int) -> int:
    """One-based index of the last word supporting this match."""
    return len(text[:end].split())


def explicit_sum(term: str, total: str, *, multiply: bool = False) -> str | None:
    # Validate that the claimed arithmetic actually holds and currencies agree.
    # Never silently change, repair or extrapolate an inconsistent statement.
    a,b=display_amount(term),display_amount(total)
    if a.startswith("$") != b.startswith("$"):
        return None
    try:
        if Decimal(a.lstrip("$"))*3 != Decimal(b.lstrip("$")):
            return None
    except InvalidOperation:
        return None
    equation=f"3 × {a} = {b}" if multiply else f"{a} + {a} + {a} = {b}"
    if len(equation)>18:
        equation=f"3 × {a} = {b}"
    return equation if len(equation)<=18 else None


def spoken_labels(caption: str, previous_caption: str = "") -> list[GraphicLabel]:
    caption = caption.lower()
    # Word boundaries before '$' drop the currency marker, so use a guarded
    # amount start instead. End guard prevents matching part of another amount.
    start=rf"(?<![\w$.-])({AMOUNT})(?![\w]|\.\d)"
    patterns = [
        ("Per installment",rf"{start}\s*(?:paid\s+)?per installment\b"),
        ("Per month",rf"{start}\s*(?:currency units\s+)?per month\b"),
        ("Per purchase",rf"{start}\s*per purchase\b"),
        ("Per purchase",rf"\bpurchases of\s+{start}\s*(?:currency units\s+)?each\b"),
        ("Total",rf"\b(?:full total is|total is)\s+{start}"),
        ("Total",rf"{start}\s+altogether\b"),
    ]
    labels: list[GraphicLabel]=[]
    for label,pat in patterns:
        for m in re.finditer(pat,caption):
            value=display_amount(m.group(1))
            if len(value)<=18:
                labels.append(GraphicLabel(label=label,value=value,revealAtWord=cue_word(caption,m.end())))
    # Only three explicitly worded arithmetic relationships are supported.
    # Joining the immediately preceding beat handles a sentence split by the
    # planner. A result becomes visible only after its support is spoken here.
    prefix=previous_caption.lower()+" " if previous_caption else ""
    joint=prefix+caption
    formulas=[
        ("Monthly sum",rf"\bthree\s+({AMOUNT})(?:-unit|\s+unit)?\s+(?:chunks|payments|charges)\s+stack into\s+({AMOUNT})\b",False,False),
        ("Monthly sum",rf"{start}\s+per installment\s+is\s+(?:still\s+)?({AMOUNT}),?\s+every time[.!?]?\s*(?:so if you have\s+)?three purchases on that\s+plan,?\s+that is\s+({AMOUNT})\s+per month\b",False,True),
        ("Total",rf"{start}\s+per purchase\s+times three purchases makes\s+({AMOUNT})\s+altogether\b",True,False),
    ]
    for label,pattern,multiply,repetition in formulas:
        for match in re.finditer(pattern,joint):
            if match.end()<=len(prefix):
                continue
            if repetition and display_amount(match.group(1))!=display_amount(match.group(2)):
                continue
            equation=explicit_sum(match.group(1),match.group(3 if repetition else 2),multiply=multiply)
            if equation:
                # Replace a redundant equality with the more explanatory,
                # equally grounded expression, without exposing it earlier.
                aliases={label,"Per month"} if label=="Monthly sum" else {label}
                labels=[item for item in labels if item.label not in aliases]
                labels.append(GraphicLabel(label=label,value=equation,
                                           revealAtWord=cue_word(caption,match.end()-len(prefix))))
    result=[];seen=set()
    for item in sorted(labels,key=lambda x:x.revealAtWord or 0):
        key=(item.label,item.value)
        if key not in seen:
            result.append(item);seen.add(key)
    return result[:3]


def choose_template(title: str, body: str, caption: str, *, final: bool) -> VisualTemplate:
    # Title has highest priority: prose may mention a transition to another shot.
    patterns=[("phone",r"\b(phone|notification|alert|price tag|payment reminder)\b"),
              ("calendar",r"\b(calendar|month square|monthly stack)\b"),
              ("ledger",r"\b(ledger|columns?|total|comparison board|diagram|identical payments|payments drop)\b"),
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


def layer(asset_id, x, y, w, h, dx=None, dy=None, *, portrait=False, grounded=None, reveal=None):
    return LayerBinding(asset_id=asset_id,x=x,y=y,width=w,height=h,endX=dx,endY=dy,
                        presentation="portrait" if portrait else None,contactShadow=grounded,revealAtWord=reveal)


def standing(asset_id: str, center_x: float, foot_y: float, height: float=.35) -> LayerBinding:
    """Original 384×512 PNGs: alpha-bearing feet are at .949 of height.

    Match the 9:16 world aspect so contain does not move the measured anchor.
    Orders of layers determine occlusion, with foreground table drawn last.
    """
    width=height*(384/512)/(9/16)
    return layer(asset_id,center_x-width/2,foot_y-.949*height,width,height,grounded=.949)


def tabletop(center_x: float=.50, foot_y: float=.75, width: float=.70) -> tuple[LayerBinding,float]:
    height=width*(9/16)/(1774/887)
    table=layer("mesa-v1",center_x-width/2,foot_y-.911*height,width,height,grounded=.911)
    # Middle of the measured visible top surface, not the top of PNG padding.
    return table,table.y+.30*height


def on_table_products(contact_y: float, width: float=.61, reveal: int|None=None) -> LayerBinding:
    height=width*(9/16)/(2172/724)
    return layer("productos-v1",.5-width/2,contact_y-.96*height,width,height,grounded=.96,reveal=reveal)


COUNT_PATTERN=r"\b(one|two|three|[123])\s+(?:(?:small|little|cheap|fictional|identical|twenty-unit|monthly|separate)\s+)*(?:purchases|buys|charges|payments|things|receipts|bricks|chunks)\b"


def grounded_count(caption: str, previous_caption: str = "") -> tuple[int,int|None]:
    """Do not let a future narrated multiplicity leak into an earlier shot."""
    numbers={"one":1,"two":2,"three":3,"1":1,"2":2,"3":3}
    current=re.search(COUNT_PATTERN,caption,re.I)
    previous=re.search(COUNT_PATTERN,previous_caption,re.I)
    if current:
        count=numbers[current.group(1).lower()]
        return count,cue_word(caption,current.end())
    if previous:
        return numbers[previous.group(1).lower()],None
    return 1,None


def repeated_installment(caption: str) -> bool:
    """Narrow evidence gate for printing the same amount on multiple blocks."""
    match=re.search(rf"(?<![\w$.-])({AMOUNT})\s+per installment\s+is\s+(?:still\s+)?({AMOUNT}),?\s+every time\b",caption,re.I)
    if match:
        return display_amount(match.group(1))==display_amount(match.group(2))
    return bool(re.search(r"\b(?:identical payments|payments of the same amount)\b",caption,re.I))


def compose(scene, index: int, total: int, previous_caption: str = "") -> ShotBinding:
    template=scene.visualTemplate or choose_template(scene.title,scene.body,scene.caption or "",final=index==total)
    caption=scene.caption or ""
    labels=spoken_labels(caption,previous_caption)
    count,count_cue=grounded_count(caption,previous_caption)
    prof=standing("don-eustaquio-frente",.74,.74)
    listening=standing("jonatan-perfil",.25,.74)
    graphic=None
    bg="salon-v1"
    def card(kind,x,y,w,h,*,one=False):
        return StoryGraphic(kind=kind,x=x,y=y,width=w,height=h,count=1 if one else count,
                            labels=labels,countRevealAtWord=None if one else count_cue)
    if template=="phone":
        # Half-body assets must be cropped intentionally inside an inset, not
        # left as bodiless characters sitting in the physical environment.
        layers=[layer("pose-verbena-jonatan-pide-numero",.04,.28,.53,.34,portrait=True)]
        graphic=card("phone",.61,.12,.35,.48)
    elif template=="products":
        table,contact=tabletop(width=.75)
        layers=[standing("jonatan-frente",.24,.68),standing("don-eustaquio-frente",.75,.68),table]
        # The verified sheet depicts exactly three illustrative products.
        # Do not silently use it for an unspecified number or a different count.
        examples=r"\bthree\s+(?:(?:small|little|cheap|fictional)\s+)*(?:purchases|things|buys)\b"
        named_three=all(re.search(rf"\b{word}\b",caption,re.I) for word in ("sneakers","hoodie","headphones"))
        if count==3 and (re.search(examples,caption+" "+previous_caption,re.I) or named_three):
            layers.append(on_table_products(contact,reveal=count_cue))
        if labels: graphic=card("ledger",.12,.07,.76,.19,one=True)
    elif template=="receipts":
        layers=[layer("pose-verbena-jonatan-sobresalto",.04,.36,.46,.30,portrait=True)]
        graphic=card("receipts",.54,.12,.42,.49)
    elif template=="conversation":
        # Johnny's verified right-facing profile establishes an eyeline to
        # Professor Eustace instead of two identical camera-facing poses.
        layers=[listening,prof]
        if labels: graphic=card("ledger",.12,.08,.76,.24,one=True)
    elif template=="calendar":
        layers=[standing("jonatan-frente",.25,.74,.29),standing("don-eustaquio-frente",.75,.74,.29)]
        graphic=card("calendar",.08,.06,.84,.38)
    elif template=="ledger":
        layers=[standing("jonatan-frente",.25,.74,.28),standing("don-eustaquio-frente",.75,.74,.28)]
        stacked=count>1 and repeated_installment(caption) and any(x.label=="Per installment" for x in labels)
        if stacked:
            graphic=card("stack",.08,.07,.84,.38)
        elif labels:
            if any(row.label=="Total" for row in labels):
                # Deliberate reaction/explanation close-ups in an arithmetic
                # payoff rather than another duplicate wide two-shot.
                layers=[layer("pose-verbena-jonatan-sobresalto",.06,.47,.41,.27,portrait=True),
                        layer("pose-pizarra-frente",.53,.47,.41,.27,portrait=True)]
                graphic=card("ledger",.08,.08,.84,.28,one=True)
            else:
                graphic=card("ledger",.08,.07,.84,.32,one=True)
    elif template=="reaction":
        layers=[layer("pose-verbena-jonatan-sobresalto",.17,.30,.66,.42,portrait=True)]
        if labels: graphic=card("ledger",.16,.07,.68,.19,one=True)
    else:
        layers=[listening,prof]
        # A spoken brick metaphor deserves a literal, intentional diagram
        # rather than relabelling a stack of generic receipts.
        if re.search(r"\bbricks?\b",caption,re.I) and re.search(r"\b(?:month|payments?|installments?)\b",caption+" "+previous_caption,re.I):
            layers=[standing("jonatan-perfil",.25,.74,.29),standing("don-eustaquio-frente",.75,.74,.29)]
            graphic=card("bricks",.10,.08,.80,.35)
        elif labels:
            graphic=card("ledger",.15,.08,.70,.25,one=True)
        elif re.search(r"\breceipts?\b",caption,re.I):
            graphic=card("receipts",.15,.08,.70,.26)
    return ShotBinding(scene_index=index,template=template,selected_by="planner" if scene.visualTemplate else "deterministic",
                       background_id=bg,layers=layers,graphic=graphic,caption_y=.81)


def bind_plan(plan: VideoPlan, catalog: VerifiedCatalog, *, preserve_narration: bool = False) -> tuple[VideoPlan,dict]:
    if catalog.channel!="wait-why" or any(s.layout!="story" for s in plan.scenes):
        raise ValueError("Only Wait Why story plans are supported.")
    if plan.asset_references(include_voice=False) or any(s.graphic for s in plan.scenes):
        raise ValueError("Binding requires an unbound, silent creative plan; existing media is never replaced.")
    if preserve_narration:
        if not plan.voiceover or not all(scene.wordTimings for scene in plan.scenes):
            raise ValueError("Expected existing narration with measured word marks.")
    elif plan.voiceover or any(scene.wordTimings for scene in plan.scenes):
        raise ValueError("Binding requires an unbound, silent creative plan unless approved narration is being preserved.")
    specs=[];scenes=[]
    for i,scene in enumerate(plan.scenes,1):
        preceding=plan.scenes[i-2].caption or "" if i>1 else ""
        shot=compose(scene,i,len(plan.scenes),preceding)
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
            "composition_profile":"wait-why-stage-v2","graphic_reveals":
                "approved word marks" if preserve_narration else "caption-word-cued; no audio alignment claimed",
            "inventory_sha256":hashlib.sha256(catalog.payload).hexdigest(),"scene_count":len(scenes),
            "shots":[s.model_dump(exclude_none=True) for s in specs],"verified_assets":list(catalog.verified.values()),
            "distinct_templates":len({s.template for s in specs}),"generation_requests":0,
            "publication_authorized":False,"editorial_approval_required":True}
    return bound,report
