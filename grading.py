import hashlib
import io
import numpy as np
from PIL import Image


def compute_image_hashes(image_bytes: bytes) -> tuple[str, str, tuple[int, int]]:
    """Return (md5_hex, 64-bit dhash_hex, (width, height)) for an uploaded image."""
    md5_hex = hashlib.md5(image_bytes).hexdigest()
    with Image.open(io.BytesIO(image_bytes)) as img:
        orig_size = img.size
        gray = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        arr = np.asarray(gray, dtype=np.int16)
        diff = arr[:, 1:] > arr[:, :-1]
        bits = 0
        for val in diff.flatten():
            bits = (bits << 1) | int(bool(val))
        dhash_hex = f"{bits:016x}"
    return md5_hex, dhash_hex, orig_size


def dhash_hamming_distance(hash_a: str, hash_b: str) -> int:
    try:
        return (int(hash_a, 16) ^ int(hash_b, 16)).bit_count()
    except Exception:
        return 64


def evaluate_decomposition_proof(
    proof_bytes: bytes,
    scan_md5: str,
    scan_dhash: str,
    waste_label: str,
    distance_km: float | None,
    location_selected: bool,
    capture_mode: str = "live_camera",
) -> dict:
    """
    Validate a decomposition proof photo and compute the Grade Point award.

    Scoring breakdown (100 points max):
      - base_disposal: 30 pts (verified waste disposal/decomposition submission)
      - unique_proof: 20 pts (fresh photo distinct from initial scan photo)
      - live_camera: 15 pts (captured live via system/device camera)
      - photo_clarity: 0-15 pts (resolution, brightness, sharpness)
      - location_checkin: 0-10 pts (10 if <= 2.5km of center, 7 if center selected, 4 otherwise)
      - stream_alignment: 10 pts (recyclable / proper stream handling)
    """
    try:
        proof_md5, proof_dhash, (width, height) = compute_image_hashes(proof_bytes)
    except Exception as exc:
        raise ValueError("Uploaded proof file is not a valid image.") from exc

    if width < 100 or height < 100:
        raise ValueError("Proof photo resolution is too small (minimum 100x100 pixels).")

    if proof_md5 == scan_md5:
        raise ValueError(
            "You uploaded the exact same photo as your waste scan. Please capture a fresh live photo showing the item being decomposed or placed at the disposal bin/center."
        )

    hamming = dhash_hamming_distance(proof_dhash, scan_dhash)
    if hamming <= 4:
        raise ValueError(
            "This proof photo appears nearly identical to your original scan photo. Please take a separate live photo showing actual disposal or decomposition."
        )

    # Analyze image clarity (sharpness + balanced exposure)
    with Image.open(io.BytesIO(proof_bytes)) as img:
        rgb = img.convert("RGB").resize((256, 256), Image.Resampling.BILINEAR)
        gray = np.asarray(rgb.convert("L"), dtype=np.float32)

    mean_brightness = float(gray.mean())
    # Discrete Laplacian approximation for sharpness
    lap = (
        gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
        - 4.0 * gray[1:-1, 1:-1]
    )
    sharpness_var = float(lap.var())

    clarity_score = 5
    if width >= 320 and height >= 320:
        clarity_score += 3
    if 35.0 <= mean_brightness <= 225.0:
        clarity_score += 4
    if sharpness_var >= 45.0:
        clarity_score += 3
    clarity_score = min(15, clarity_score)

    # Live camera verification bonus
    is_live = (capture_mode or "").strip().lower() == "live_camera"
    live_camera_score = 15 if is_live else 0

    # Location check-in bonus
    if location_selected and distance_km is not None and distance_km <= 2.5:
        location_score = 10
    elif location_selected:
        location_score = 7
    else:
        location_score = 4

    # Stream alignment bonus
    stream_score = 10 if waste_label != "trash" else 7

    base_score = 30
    unique_score = 20

    total_score = min(
        100,
        base_score
        + unique_score
        + live_camera_score
        + clarity_score
        + location_score
        + stream_score,
    )

    # Map total_score -> Letter Grade, GPA value (out of 10), and Grade Points
    if total_score >= 90:
        letter_grade, gpa_value, grade_points = "A+", 10.0, 50
        feedback_en = "Outstanding live-verified decomposition! Crisp camera proof and close location check-in."
        feedback_hi = "शानदार लाइव-सत्यापित निपटान! स्पष्ट कैमरा फोटो और नजदीकी केंद्र सत्यापन के लिए पूर्ण ग्रेड पॉइंट।"
    elif total_score >= 80:
        letter_grade, gpa_value, grade_points = "A", 9.0, 40
        feedback_en = "Great job! Live decomposition photo verified and proper SWM 2026 disposal."
        feedback_hi = "बहुत बढ़िया! लाइव निपटान फोटो सत्यापित और सही SWM 2026 श्रेणी में निस्तारण।"
    elif total_score >= 70:
        letter_grade, gpa_value, grade_points = "B+", 8.0, 32
        feedback_en = "Good disposal verified! Use Live Camera & a center within 2.5 km for an A+."
        feedback_hi = "अच्छा निस्तारण सत्यापित! A+ ग्रेड के लिए लाइव कैमरा और 2.5 किमी के भीतर केंद्र चुनें।"
    elif total_score >= 60:
        letter_grade, gpa_value, grade_points = "B", 7.0, 25
        feedback_en = "Verified submission! Take a live camera photo in good lighting next time for higher Grade Points."
        feedback_hi = "सबमिशन सत्यापित! अधिक ग्रेड पॉइंट के लिए अगली बार लाइव कैमरे से स्पष्ट फोटो लें।"
    else:
        letter_grade, gpa_value, grade_points = "C", 6.0, 18
        feedback_en = "Disposal recorded. Capture a live camera photo at the nearest center for bonus Grade Points."
        feedback_hi = "निपटान दर्ज किया गया। बोनस ग्रेड पॉइंट के लिए नजदीकी केंद्र पर लाइव कैमरा फोटो लें।"

    return {
        "proof_md5": proof_md5,
        "proof_dhash": proof_dhash,
        "score": total_score,
        "letter_grade": letter_grade,
        "gpa_value": gpa_value,
        "grade_points_awarded": grade_points,
        "feedback_en": feedback_en,
        "feedback_hi": feedback_hi,
        "breakdown": {
            "base_disposal": base_score,
            "unique_proof": unique_score,
            "live_camera": live_camera_score,
            "photo_clarity": clarity_score,
            "location_checkin": location_score,
            "stream_alignment": stream_score,
        },
        "diagnostics": {
            "capture_mode": "live_camera" if is_live else "file_upload",
            "resolution": f"{width}x{height}",
            "hamming_from_scan": hamming,
            "brightness": round(mean_brightness, 1),
            "sharpness": round(sharpness_var, 1),
        },
    }
