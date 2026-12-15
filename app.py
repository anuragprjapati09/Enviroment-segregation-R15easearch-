import os
import threading
import uuid
from contextlib import asynccontextmanager

import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import uvicorn

from auth import (
    create_access_token,
    get_current_user,
    get_current_user_optional,
    hash_password,
    verify_password,
)
from database import (
    create_scan,
    create_user,
    get_scan_for_user,
    get_user_by_identifier,
    get_user_dashboard,
    init_db,
    record_decomposition,
)
from grading import compute_image_hashes, evaluate_decomposition_proof
from locations import CITY_COORDS, find_nearest_locations

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")
SCANS_DIR = os.path.join(UPLOADS_DIR, "scans")
PROOFS_DIR = os.path.join(UPLOADS_DIR, "proofs")
WEIGHTS_PATH = os.path.join(BASE_DIR, "ecosmart_results_v3", "best_tarnet_v3.pth")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(SCANS_DIR, exist_ok=True)
os.makedirs(PROOFS_DIR, exist_ok=True)

# ==============================================================================
# 1. MODEL ARCHITECTURE & SWM 2026 GUIDANCE (TAR-Net v3)
# ==============================================================================
CLASSES = ["cardboard", "glass", "metal", "paper", "plastic", "trash"]

SWM_2026_GUIDANCE = {
    "metal": {
        "stream": "Dry Recyclable Waste (Blue Bin)",
        "en": "Rinse food residue, crush cans to save volume, and place in the Dry Recyclable (Blue) bin or sell via an authorized kabadiwala / MRF.",
        "hi": "खाद्य अवशेष धो लें, जगह बचाने के लिए डिब्बों को दबा दें, और सूखे पुनर्चक्रण (नीले) डिब्बे में डालें या अधिकृत कबाड़ीवाले को दें।",
    },
    "plastic": {
        "stream": "Dry Recyclable Waste (Blue Bin)",
        "en": "Empty liquids, remove caps/labels if possible, and place in the Dry Recyclable (Blue) bin.",
        "hi": "तरल पदार्थ खाली करें और सूखे पुनर्चक्रण (नीले) डिब्बे में डालें।",
    },
    "paper": {
        "stream": "Dry Recyclable Waste (Blue Bin)",
        "en": "Keep dry and unsoiled; flatten and place in the Dry Recyclable (Blue) bin.",
        "hi": "सूखा और साफ रखें; मोड़कर नीले डिब्बे में डालें।",
    },
    "cardboard": {
        "stream": "Dry Recyclable Waste (Blue Bin)",
        "en": "Flatten boxes and remove plastic tape before placing in the Dry Recyclable (Blue) bin.",
        "hi": "डिब्बों को चपटा करें और नीले डिब्बे में डालने से पहले प्लास्टिक टेप हटा दें।",
    },
    "glass": {
        "stream": "Dry Recyclable Waste (Blue Bin)",
        "en": "Rinse carefully without breaking and place in the Dry Recyclable (Blue) bin.",
        "hi": "बिना तोड़े सावधानी से धोएं और नीले डिब्बे में रखें।",
    },
    "trash": {
        "stream": "Residual / Special Care Waste (Black/Red Bin)",
        "en": "Non-recyclable residual waste. Wrap securely and dispose of in the designated residual/sanitary stream per SWM Rules, 2026.",
        "hi": "गैर-पुनर्चक्रण योग्य कचरा। इसे सुरक्षित रूप से लपेटें और निर्धारित डिब्बे में डालें।",
    },
}


class EcoSmartClassifier:
    def __init__(self, weights_path=WEIGHTS_PATH):
        if not os.path.exists(weights_path):
            raise FileNotFoundError(f"Weights not found at: {os.path.abspath(weights_path)}")

        import cv2
        import torch
        import torch.nn as nn
        import torch.nn.functional as F
        from torchvision import models

        self._cv2 = cv2
        self._torch = torch

        class CBAM(nn.Module):
            def __init__(self, channels, reduction=8):
                super().__init__()
                self.mlp = nn.Sequential(
                    nn.Linear(channels, channels // reduction, bias=False),
                    nn.SiLU(),
                    nn.Linear(channels // reduction, channels, bias=False),
                )
                self.spatial = nn.Conv2d(2, 1, kernel_size=7, padding=3, bias=False)

            def forward(self, x):
                b, c, _, _ = x.size()
                avg_p = F.adaptive_avg_pool2d(x, 1).view(b, c)
                max_p = F.adaptive_max_pool2d(x, 1).view(b, c)
                ch_att = torch.sigmoid(self.mlp(avg_p) + self.mlp(max_p)).view(b, c, 1, 1)
                x = x * ch_att
                sp_att = torch.sigmoid(
                    self.spatial(
                        torch.cat([x.mean(1, keepdim=True), x.max(1, keepdim=True)[0]], dim=1)
                    )
                )
                return x * sp_att

        class TARNetV3(nn.Module):
            def __init__(self, num_classes=6):
                super().__init__()
                base = models.efficientnet_b0(weights=None)
                self.rgb_stream = base.features
                self.edge_stream = nn.Sequential(
                    nn.Conv2d(1, 16, kernel_size=3, stride=2, padding=1, bias=False),
                    nn.BatchNorm2d(16),
                    nn.SiLU(),
                    nn.Conv2d(16, 32, kernel_size=3, stride=2, padding=1, bias=False),
                    nn.BatchNorm2d(32),
                    nn.SiLU(),
                    nn.Conv2d(32, 48, kernel_size=3, stride=2, padding=1, bias=False),
                    nn.BatchNorm2d(48),
                    nn.SiLU(),
                    nn.Conv2d(48, 64, kernel_size=3, stride=2, padding=1, bias=False),
                    nn.BatchNorm2d(64),
                    nn.SiLU(),
                    nn.AdaptiveAvgPool2d((8, 8)),
                )
                self.fusion_conv = nn.Sequential(
                    nn.Conv2d(1280 + 64, 256, kernel_size=1, bias=False),
                    nn.BatchNorm2d(256),
                    nn.SiLU(),
                    nn.Conv2d(256, 256, kernel_size=3, padding=2, dilation=2, groups=256, bias=False),
                    nn.BatchNorm2d(256),
                    nn.SiLU(),
                    nn.Conv2d(256, 256, kernel_size=1, bias=False),
                    nn.BatchNorm2d(256),
                    nn.SiLU(),
                )
                self.cbam = CBAM(256, reduction=8)
                self.classifier = nn.Sequential(
                    nn.AdaptiveAvgPool2d(1),
                    nn.Flatten(),
                    nn.Dropout(0.3),
                    nn.Linear(256, num_classes),
                )

            def forward(self, rgb, edge):
                f_rgb = self.rgb_stream(rgb)
                f_edge = self.edge_stream(edge)
                if f_edge.shape[-2:] != f_rgb.shape[-2:]:
                    f_edge = F.adaptive_avg_pool2d(f_edge, f_rgb.shape[-2:])
                fused = self.cbam(self.fusion_conv(torch.cat([f_rgb, f_edge], dim=1)))
                return self.classifier(fused)

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = TARNetV3(num_classes=len(CLASSES)).to(self.device)
        self.model.load_state_dict(
            torch.load(weights_path, map_location=self.device, weights_only=True)
        )
        self.model.eval()
        self.mean = torch.tensor([0.485, 0.456, 0.406], device=self.device).view(1, 3, 1, 1)
        self.std = torch.tensor([0.229, 0.224, 0.225], device=self.device).view(1, 3, 1, 1)

    def predict_from_bytes(self, file_bytes, use_tta=True):
        cv2 = self._cv2
        torch = self._torch

        arr = np.frombuffer(file_bytes, np.uint8)
        img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img_bgr is None:
            raise ValueError("Could not decode uploaded image")

        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        img_rgb = cv2.resize(img_rgb, (256, 256), interpolation=cv2.INTER_AREA)

        rgb = (
            torch.from_numpy(img_rgb).permute(2, 0, 1).unsqueeze(0).float().to(self.device)
            / 255.0
        )
        rgb = (rgb - self.mean) / self.std

        gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
        sobelx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        sobely = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        edge_mag = np.sqrt(sobelx**2 + sobely**2)
        edge_mag = (edge_mag - edge_mag.mean()) / (edge_mag.std() + 1e-6)
        edge = torch.from_numpy(edge_mag).unsqueeze(0).unsqueeze(0).float().to(self.device)

        with torch.inference_mode():
            logits = self.model(rgb, edge)
            if use_tta:
                l2 = self.model(torch.flip(rgb, [3]), torch.flip(edge, [3]))
                l3 = self.model(torch.flip(rgb, [2]), torch.flip(edge, [2]))
                l4 = self.model(torch.rot90(rgb, 1, [2, 3]), torch.rot90(edge, 1, [2, 3]))
                logits = (logits + l2 + l3 + l4) / 4.0
            probs = torch.softmax(logits, dim=1)[0].cpu().numpy()

        ranked_idx = np.argsort(probs)[::-1]
        top3 = [
            {"label": CLASSES[i], "confidence": round(float(probs[i]) * 100, 2)}
            for i in ranked_idx[:3]
        ]
        top = top3[0]
        info = SWM_2026_GUIDANCE[top["label"]]

        return {
            "primary_label": top["label"],
            "confidence": top["confidence"],
            "requires_user_confirmation": top["confidence"] < 75.0,
            "alternatives": top3[1:],
            "swm_stream": info["stream"],
            "guidance_en": info["en"],
            "guidance_hi": info["hi"],
            "eco_points_awarded": 10 if top["label"] != "trash" else 5,
        }


# ==============================================================================
# 2. FASTAPI APP, LAZY MODEL WARMUP, DATABASE & AUTHENTICATION SETUP
# ==============================================================================
_classifier: EcoSmartClassifier | None = None
_classifier_lock = threading.Lock()


def get_classifier() -> EcoSmartClassifier:
    global _classifier
    if _classifier is not None:
        return _classifier
    with _classifier_lock:
        if _classifier is None:
            _classifier = EcoSmartClassifier(WEIGHTS_PATH)
    return _classifier


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # Pre-warm TAR-Net v3 in background so /login and static pages respond immediately
    threading.Thread(target=get_classifier, daemon=True).start()
    yield


app = FastAPI(title="EcoSmart AI Waste Segregation & Grade Rewards", lifespan=lifespan)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=80)
    username: str = Field(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=100)
    city: str = Field(default="New Delhi", max_length=60)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=4, max_length=100)


def _save_upload_file(folder: str, prefix: str, image_bytes: bytes, orig_filename: str | None) -> str:
    ext = ".jpg"
    if orig_filename and "." in orig_filename:
        cand = os.path.splitext(orig_filename)[1].lower()
        if cand in {".jpg", ".jpeg", ".png", ".webp"}:
            ext = cand
    fname = f"{prefix}_{uuid.uuid4().hex[:10]}{ext}"
    full_path = os.path.join(folder, fname)
    with open(full_path, "wb") as f:
        f.write(image_bytes)
    rel_sub = "scans" if folder == SCANS_DIR else "proofs"
    return f"/uploads/{rel_sub}/{fname}"


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="ecosmart_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
    )


# ==============================================================================
# 3. PAGE ROUTES
# ==============================================================================
@app.get("/", response_class=HTMLResponse)
def home(user=Depends(get_current_user_optional)):
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/login", response_class=HTMLResponse)
def login_page(switch: int = 0, user=Depends(get_current_user_optional)):
    if user and not switch:
        return RedirectResponse(url="/", status_code=302)
    return FileResponse(os.path.join(STATIC_DIR, "login.html"))


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "model": "TAR-Net v3",
        "model_ready": _classifier is not None,
        "device": str(_classifier.device) if _classifier is not None else "warming",
        "classes": CLASSES,
    }


# ==============================================================================
# 4. AUTH ENDPOINTS
# ==============================================================================
@app.post("/api/auth/register")
def register(payload: RegisterRequest, response: Response):
    if "@" not in payload.email or "." not in payload.email:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if get_user_by_identifier(payload.email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    if get_user_by_identifier(payload.username):
        raise HTTPException(status_code=409, detail="This username is already taken.")

    pw_hash = hash_password(payload.password)
    user = create_user(
        full_name=payload.full_name,
        username=payload.username,
        email=payload.email,
        password_hash=pw_hash,
        city=payload.city,
    )
    token = create_access_token(user["id"], user["username"])
    _set_auth_cookie(response, token)
    dashboard = get_user_dashboard(user["id"])
    return {"access_token": token, "token_type": "bearer", **dashboard}


@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response):
    user = get_user_by_identifier(payload.identifier)
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/username or password.",
        )

    token = create_access_token(user["id"], user["username"])
    _set_auth_cookie(response, token)
    dashboard = get_user_dashboard(user["id"])
    return {"access_token": token, "token_type": "bearer", **dashboard}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie("ecosmart_token")
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def me(user: dict = Depends(get_current_user)):
    return get_user_dashboard(user["id"])


# ==============================================================================
# 5. WASTE DETECTION + NEAREST LOCATION + DECOMPOSITION GRADING ENDPOINTS
# ==============================================================================
@app.post("/predict")
async def predict(
    file: UploadFile = File(...),
    lat: float | None = Form(default=None),
    lng: float | None = Form(default=None),
    tta: bool = Form(default=True),
    user: dict = Depends(get_current_user),
):
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty file uploaded.")

    try:
        clf = get_classifier()
        result = clf.predict_from_bytes(image_bytes, use_tta=tta)
        img_md5, img_dhash, _ = compute_image_hashes(image_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    image_url = _save_upload_file(SCANS_DIR, f"u{user['id']}", image_bytes, file.filename)

    scan = create_scan(
        user_id=user["id"],
        primary_label=result["primary_label"],
        confidence=result["confidence"],
        swm_stream=result["swm_stream"],
        eco_points_awarded=result["eco_points_awarded"],
        image_md5=img_md5,
        image_dhash=img_dhash,
        image_path=image_url,
    )

    # Resolve coordinates: GPS -> user city -> New Delhi fallback
    if lat is None or lng is None:
        city_lat, city_lng = CITY_COORDS.get(user.get("city", "New Delhi"), (28.6139, 77.2090))
        lat, lng = city_lat, city_lng

    nearest = find_nearest_locations(
        lat=float(lat),
        lng=float(lng),
        waste_type=result["primary_label"],
        limit=5,
    )

    dashboard = get_user_dashboard(user["id"])
    return {
        **result,
        "scan_id": scan["id"],
        "scan_image_url": image_url,
        "nearest_locations": nearest,
        "dashboard": dashboard,
    }


@app.get("/api/locations/nearest")
def nearest_locations(
    waste_type: str = Query(default="plastic"),
    lat: float | None = Query(default=None),
    lng: float | None = Query(default=None),
    city: str | None = Query(default=None),
    user: dict = Depends(get_current_user),
):
    if lat is None or lng is None:
        chosen_city = city or user.get("city", "New Delhi")
        lat, lng = CITY_COORDS.get(chosen_city, (28.6139, 77.2090))
    return find_nearest_locations(lat=float(lat), lng=float(lng), waste_type=waste_type, limit=6)


@app.post("/api/decompositions/submit")
async def submit_decomposition(
    scan_id: int = Form(...),
    location_id: str = Form(default="ward-blue-1"),
    location_name: str = Form(default="Nearest SWM 2026 Decomposition Point"),
    location_type: str = Form(default="Municipal Eco Center"),
    distance_km: float | None = Form(default=None),
    user_lat: float | None = Form(default=None),
    user_lng: float | None = Form(default=None),
    notes: str = Form(default=""),
    capture_mode: str = Form(default="file_upload"),
    proof_file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    scan = get_scan_for_user(scan_id, user["id"])
    if not scan:
        raise HTTPException(status_code=404, detail="Waste scan record not found for your account.")
    if scan["status"] == "decomposed":
        raise HTTPException(
            status_code=409,
            detail="Grade points have already been awarded for this waste item.",
        )

    proof_bytes = await proof_file.read()
    if not proof_bytes:
        raise HTTPException(status_code=400, detail="Please capture or upload a decomposition proof photo.")

    try:
        evaluation = evaluate_decomposition_proof(
            proof_bytes=proof_bytes,
            scan_md5=scan["image_md5"],
            scan_dhash=scan["image_dhash"],
            waste_label=scan["primary_label"],
            distance_km=distance_km,
            location_selected=bool(location_id),
            capture_mode=capture_mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    proof_url = _save_upload_file(
        PROOFS_DIR, f"u{user['id']}_s{scan_id}", proof_bytes, proof_file.filename
    )

    try:
        decomp = record_decomposition(
            scan_id=scan_id,
            user_id=user["id"],
            waste_label=scan["primary_label"],
            location_id=location_id,
            location_name=location_name,
            location_type=location_type,
            distance_km=distance_km,
            user_lat=user_lat,
            user_lng=user_lng,
            proof_md5=evaluation["proof_md5"],
            proof_dhash=evaluation["proof_dhash"],
            proof_path=proof_url,
            score=evaluation["score"],
            letter_grade=evaluation["letter_grade"],
            gpa_value=evaluation["gpa_value"],
            grade_points_awarded=evaluation["grade_points_awarded"],
            breakdown=evaluation["breakdown"],
            notes=notes.strip()[:300],
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    dashboard = get_user_dashboard(user["id"])
    return {
        "decomposition_id": decomp["id"],
        "scan_id": scan_id,
        "waste_label": scan["primary_label"],
        "proof_image_url": proof_url,
        "score": evaluation["score"],
        "letter_grade": evaluation["letter_grade"],
        "gpa_value": evaluation["gpa_value"],
        "grade_points_awarded": evaluation["grade_points_awarded"],
        "feedback_en": evaluation["feedback_en"],
        "feedback_hi": evaluation["feedback_hi"],
        "breakdown": evaluation["breakdown"],
        "diagnostics": evaluation["diagnostics"],
        "dashboard": dashboard,
    }


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    uvicorn.run(app, host="0.0.0.0", port=port)
