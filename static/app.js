const CITY_COORDS = {
    "New Delhi": [28.6139, 77.2090],
    "Noida": [28.5355, 77.3910],
    "Gurugram": [28.4595, 77.0266],
    "Mumbai": [19.0760, 72.8777],
    "Bengaluru": [12.9716, 77.5946],
    "Pune": [18.5204, 73.8567],
    "Hyderabad": [17.3850, 78.4867],
    "Chennai": [13.0827, 80.2707],
    "Kolkata": [22.5726, 88.3639],
    "Lucknow": [26.8467, 80.9462],
    "Jaipur": [26.9124, 75.7873],
    "Ahmedabad": [23.0225, 72.5714],
    "Indore": [22.7196, 75.8577],
    "Bhopal": [23.2599, 77.4126],
    "Chandigarh": [30.7333, 76.7794]
};

const GUIDE_DATA = {
    plastic: {
        bin: "Dry Recyclable (Blue Bin)",
        fact: "1 T-shirt = around 15 plastic bottles saved from landfill.",
        stats: [["+50 GP", "Max Grade"], ["Blue Bin", "Stream"], ["100%", "Dry & Empty"]],
        items: [["🧴", "Water Bottles"], ["🥡", "Food Tubs"], ["🧼", "Shampoo Jugs"], ["🥤", "Clean Cups"]],
        en: "Empty liquids, remove caps/labels if possible, and place in the Dry Recyclable (Blue) bin.",
        hi: "तरल पदार्थ खाली करें और सूखे पुनर्चक्रण (नीले) डिब्बे में डालें।"
    },
    paper: {
        bin: "Dry Recyclable (Blue Bin)",
        fact: "Recycling 1 ton of clean paper saves ~17 mature trees.",
        stats: [["+50 GP", "Max Grade"], ["Blue Bin", "Stream"], ["Keep Dry", "Rule"]],
        items: [["📰", "Newspapers"], ["📓", "Notebooks"], ["✉️", "Envelopes"], ["🛍️", "Paper Bags"]],
        en: "Keep dry and unsoiled; flatten and place in the Dry Recyclable (Blue) bin.",
        hi: "सूखा और साफ रखें; मोड़कर नीले डिब्बे में डालें।"
    },
    cardboard: {
        bin: "Dry Recyclable (Blue Bin)",
        fact: "Flattening boxes saves up to 70% bin & collection truck space.",
        stats: [["+50 GP", "Max Grade"], ["Blue Bin", "Stream"], ["No Tape", "Prep"]],
        items: [["📦", "Shipping Boxes"], ["🥣", "Cereal Cartons"], ["🧻", "Paper Rolls"], ["🗂️", "Kraft Sleeves"]],
        en: "Flatten boxes and remove plastic tape before placing in the Dry Recyclable (Blue) bin.",
        hi: "डिब्बों को चपटा करें और नीले डिब्बे में डालने से पहले प्लास्टिक टेप हटा दें।"
    },
    metal: {
        bin: "Dry Recyclable (Blue Bin)",
        fact: "Recycling an aluminum can saves 95% of the energy to make a new one.",
        stats: [["+50 GP", "Max Grade"], ["Blue Bin", "Stream"], ["Rinse", "Prep"]],
        items: [["🥫", "Food Tins"], ["🥤", "Soda Cans"], ["🫕", "Clean Foil"], ["🍾", "Metal Lids"]],
        en: "Rinse food residue, crush cans to save volume, and place in the Dry Recyclable (Blue) bin or sell via an authorized kabadiwala / MRF.",
        hi: "खाद्य अवशेष धो लें, जगह बचाने के लिए डिब्बों को दबा दें, और सूखे पुनर्चक्रण (नीले) डिब्बे में डालें या अधिकृत कबाड़ीवाले को दें।"
    },
    glass: {
        bin: "Dry Recyclable (Blue Bin)",
        fact: "Glass is 100% recyclable endlessly without losing purity or quality.",
        stats: [["+50 GP", "Max Grade"], ["Blue Bin", "Stream"], ["Unbroken", "Care"]],
        items: [["🫙", "Pickle Jars"], ["🍾", "Glass Bottles"], ["🧴", "Sauce Bottles"], ["🥛", "Drink Containers"]],
        en: "Rinse carefully without breaking and place in the Dry Recyclable (Blue) bin.",
        hi: "बिना तोड़े सावधानी से धोएं और नीले डिब्बे में रखें।"
    },
    trash: {
        bin: "Residual / Special Care (Black/Red Bin)",
        fact: "Keeping residual waste separate prevents contamination of clean recyclables.",
        stats: [["+40 GP", "Max Grade"], ["Black/Red", "Stream"], ["Wrap Safe", "Rule"]],
        items: [["🧻", "Soiled Tissues"], ["🩹", "Sanitary Items"], ["🥡", "Greasy Wrappers"], ["🍬", "Multi-layer Foil"]],
        en: "Non-recyclable residual waste. Wrap securely and dispose of in the designated residual/sanitary stream per SWM Rules, 2026.",
        hi: "गैर-पुनर्चक्रण योग्य कचरा। इसे सुरक्षित रूप से लपेटें और निर्धारित डिब्बे में डालें।"
    }
};

let selectedFile = null;
let selectedProofFile = null;
let langMode = "both";
let activeGuide = "plastic";

let userLat = 28.6139;
let userLng = 77.2090;
let currentScanId = null;
let currentWasteLabel = "plastic";
let currentLocations = [];
let selectedLocation = null;

let proofCaptureMode = "live_camera";
let cameraTarget = "scan"; // "scan" | "proof"
let cameraStream = null;
let cameraFacing = "environment";

let mapInstance = null;
let mapMarkersLayer = null;

function authHeaders() {
    const token = localStorage.getItem("ecosmart_token");
    return token ? { Authorization: `Bearer ${token}` } : {};
}

async function apiFetch(url, options = {}) {
    const headers = { ...(options.headers || {}), ...authHeaders() };
    const res = await fetch(url, { ...options, headers, credentials: "same-origin" });
    if (res.status === 401) {
        localStorage.removeItem("ecosmart_token");
        window.location.href = "/login";
        throw new Error("Unauthorized");
    }
    return res;
}

function setStepper(stage) {
    for (let i = 1; i <= 3; i++) {
        const el = document.getElementById(`stepper-${i}`);
        el.classList.remove("active", "done");
        if (i < stage) el.classList.add("done");
        else if (i === stage) el.classList.add("active");
    }
}

function switchTab(tab) {
    document.querySelectorAll(".screen").forEach(el => el.classList.remove("active"));
    document.querySelectorAll(".nav-btn, .top-tab-btn").forEach(el => el.classList.remove("active"));
    document.getElementById("screen-" + tab).classList.add("active");
    const mobileBtn = document.getElementById("nav-" + tab);
    const topBtn = document.getElementById("top-nav-" + tab);
    if (mobileBtn) mobileBtn.classList.add("active");
    if (topBtn) topBtn.classList.add("active");
    document.querySelector(".content").scrollTop = 0;

    if (tab === "scan" && mapInstance) {
        setTimeout(() => mapInstance.invalidateSize(), 150);
    }
}

function toggleLang() {
    langMode = langMode === "both" ? "en" : langMode === "en" ? "hi" : "both";
    const labels = { both: "EN / HI", en: "EN", hi: "HI" };
    document.getElementById("langBtn").textContent = labels[langMode];
    applyLangVisibility();
}

function applyLangVisibility() {
    const enBox = document.getElementById("guidanceEnBox");
    const hiBox = document.getElementById("guidanceHiBox");
    if (!enBox || !hiBox) return;
    enBox.style.display = (langMode === "both" || langMode === "en") ? "block" : "none";
    hiBox.style.display = (langMode === "both" || langMode === "hi") ? "block" : "none";
}

function onCityChange() {
    const city = document.getElementById("citySelect").value;
    const coords = CITY_COORDS[city] || [28.6139, 77.2090];
    userLat = coords[0];
    userLng = coords[1];
    document.getElementById("locStatus").textContent = `Using city coordinates: ${city} (${userLat.toFixed(4)}, ${userLng.toFixed(4)})`;
    if (currentScanId) {
        refreshNearestLocations();
    }
}

function detectUserGPS() {
    const status = document.getElementById("locStatus");
    if (!navigator.geolocation) {
        status.textContent = "GPS not supported in this browser. Using selected city.";
        return;
    }
    status.textContent = "Detecting your live GPS coordinates...";
    navigator.geolocation.getCurrentPosition(
        pos => {
            userLat = pos.coords.latitude;
            userLng = pos.coords.longitude;
            status.textContent = `Live GPS locked: ${userLat.toFixed(4)}, ${userLng.toFixed(4)}`;
            if (currentScanId) {
                refreshNearestLocations();
            }
        },
        () => {
            status.textContent = "GPS permission denied. Using selected city coordinates.";
        },
        { enableHighAccuracy: true, timeout: 7000 }
    );
}

// Drag & Drop for Waste Image
const dropzone = document.getElementById("dropzone");
dropzone.addEventListener("dragover", e => {
    e.preventDefault();
    dropzone.classList.add("dragover");
});
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", e => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
        setPreviewFile(e.dataTransfer.files[0]);
    }
});

function handleFileSelect(event) {
    const file = event.target.files[0];
    if (file) setPreviewFile(file, false);
}

function setPreviewFile(file, fromCamera = false) {
    selectedFile = file;
    document.getElementById("previewImg").src = URL.createObjectURL(file);
    document.getElementById("previewBox").style.display = "block";
    document.getElementById("dropzone").style.display = "none";
    document.getElementById("scanCaptureBadge").style.display = fromCamera ? "inline-block" : "none";
}

function clearSelection() {
    selectedFile = null;
    currentScanId = null;
    selectedLocation = null;
    document.getElementById("fileInput").value = "";
    document.getElementById("previewBox").style.display = "none";
    document.getElementById("dropzone").style.display = "block";
    document.getElementById("scanCaptureBadge").style.display = "none";
    document.getElementById("resultWrapper").classList.remove("visible");
    document.getElementById("emptyStageCard").style.display = "block";
    document.getElementById("gradeResultCard").classList.remove("visible");
    document.getElementById("proofSection").style.display = "block";
    clearProofSelection();
    setStepper(1);
}

function handleProofSelect(event) {
    const file = event.target.files[0];
    if (!file) return;
    setProofFile(file, "file_upload");
}

function setProofFile(file, mode = "live_camera") {
    selectedProofFile = file;
    proofCaptureMode = mode;
    document.getElementById("proofPreviewImg").src = URL.createObjectURL(file);
    document.getElementById("proofPreviewBox").style.display = "block";
    document.getElementById("proofDropzone").style.display = "none";
    document.getElementById("proofErrorBox").style.display = "none";

    const badge = document.getElementById("proofCaptureBadge");
    if (mode === "live_camera") {
        badge.textContent = "🔴 Live Camera Verified (+15 Bonus)";
        badge.style.background = "var(--deep-olive)";
        badge.style.color = "var(--sun)";
    } else {
        badge.textContent = "📁 File Upload (No Live Bonus)";
        badge.style.background = "#FFF1EF";
        badge.style.color = "#8A1F15";
    }
}

function clearProofSelection() {
    selectedProofFile = null;
    proofCaptureMode = "live_camera";
    document.getElementById("proofInput").value = "";
    document.getElementById("proofPreviewBox").style.display = "none";
    document.getElementById("proofDropzone").style.display = "block";
    document.getElementById("proofErrorBox").style.display = "none";
}

async function openCamera(target) {
    cameraTarget = target;
    const modal = document.getElementById("cameraModal");
    const titleEl = document.getElementById("cameraModalTitle");
    const errEl = document.getElementById("cameraErrorMsg");
    const videoEl = document.getElementById("cameraVideo");
    const snapBtn = document.getElementById("snapPhotoBtn");

    titleEl.textContent =
        target === "scan"
            ? "System Camera • Capture Garbage Photo"
            : "Live Proof • Capture Decomposition Photo";
    errEl.style.display = "none";
    videoEl.style.display = "block";
    snapBtn.disabled = false;
    modal.classList.add("open");

    await startCameraStream();
}

async function startCameraStream() {
    stopCameraStream();
    const videoEl = document.getElementById("cameraVideo");
    const errEl = document.getElementById("cameraErrorMsg");
    const snapBtn = document.getElementById("snapPhotoBtn");

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        videoEl.style.display = "none";
        errEl.style.display = "block";
        errEl.innerHTML =
            "System camera API is blocked or unavailable in this browser context.<br/>Make sure you open the app on <strong>localhost</strong> or <strong>HTTPS</strong>, or use the file upload option.";
        snapBtn.disabled = true;
        return;
    }

    try {
        cameraStream = await navigator.mediaDevices.getUserMedia({
            video: {
                facingMode: { ideal: cameraFacing },
                width: { ideal: 1280 },
                height: { ideal: 720 }
            },
            audio: false
        });
        videoEl.srcObject = cameraStream;
    } catch (err) {
        // Fallback to any available camera without facingMode constraint
        try {
            cameraStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
            videoEl.srcObject = cameraStream;
        } catch (err2) {
            videoEl.style.display = "none";
            errEl.style.display = "block";
            errEl.innerHTML =
                `Could not access system camera (${escapeHtml(err2.message || err2.name)}).<br/>Please grant camera permission in your browser or use the upload fallback.`;
            snapBtn.disabled = true;
        }
    }
}

function stopCameraStream() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(t => t.stop());
        cameraStream = null;
    }
    const videoEl = document.getElementById("cameraVideo");
    if (videoEl) videoEl.srcObject = null;
}

async function switchCamera() {
    cameraFacing = cameraFacing === "environment" ? "user" : "environment";
    await startCameraStream();
}

function compressImageFile(file, maxDim = 640, quality = 0.85) {
    return new Promise(resolve => {
        const img = new Image();
        const objUrl = URL.createObjectURL(file);
        img.onload = () => {
            URL.revokeObjectURL(objUrl);
            let w = img.naturalWidth || img.width;
            let h = img.naturalHeight || img.height;
            if (w <= maxDim && h <= maxDim && file.size <= 180 * 1024) {
                resolve(file);
                return;
            }
            const scale = Math.min(1, maxDim / Math.max(w, h));
            w = Math.max(120, Math.round(w * scale));
            h = Math.max(120, Math.round(h * scale));
            const canvas = document.createElement("canvas");
            canvas.width = w;
            canvas.height = h;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(img, 0, 0, w, h);
            canvas.toBlob(
                blob => {
                    if (!blob) {
                        resolve(file);
                        return;
                    }
                    const outName = (file.name || "photo.jpg").replace(/\.[^.]+$/, "") + ".jpg";
                    resolve(new File([blob], outName, { type: "image/jpeg" }));
                },
                "image/jpeg",
                quality
            );
        };
        img.onerror = () => {
            URL.revokeObjectURL(objUrl);
            resolve(file);
        };
        img.src = objUrl;
    });
}

function captureCameraFrame() {
    const videoEl = document.getElementById("cameraVideo");
    const canvas = document.getElementById("cameraCanvas");
    if (!videoEl.videoWidth || !videoEl.videoHeight) return;

    const maxDim = 640;
    const scale = Math.min(1, maxDim / Math.max(videoEl.videoWidth, videoEl.videoHeight));
    canvas.width = Math.round(videoEl.videoWidth * scale);
    canvas.height = Math.round(videoEl.videoHeight * scale);
    const ctx = canvas.getContext("2d");
    ctx.drawImage(videoEl, 0, 0, canvas.width, canvas.height);

    canvas.toBlob(
        blob => {
            if (!blob) return;
            const ts = Date.now();
            const fname =
                cameraTarget === "scan" ? `live_garbage_${ts}.jpg` : `live_decompose_${ts}.jpg`;
            const capturedFile = new File([blob], fname, { type: "image/jpeg" });

            if (cameraTarget === "scan") {
                setPreviewFile(capturedFile, true);
            } else {
                setProofFile(capturedFile, "live_camera");
            }
            closeCamera();
        },
        "image/jpeg",
        0.85
    );
}

function closeCamera() {
    stopCameraStream();
    document.getElementById("cameraModal").classList.remove("open");
}

async function classifyWaste() {
    if (!selectedFile) {
        openCamera("scan");
        return;
    }

    const btn = document.getElementById("classifyBtn");
    const loading = document.getElementById("loadingCard");
    const resultWrapper = document.getElementById("resultWrapper");

    btn.disabled = true;
    loading.style.display = "block";

    try {
        const uploadFile = await compressImageFile(selectedFile, 640, 0.85);
        const formData = new FormData();
        formData.append("file", uploadFile);
        formData.append("lat", String(userLat));
        formData.append("lng", String(userLng));

        const res = await apiFetch("/predict", { method: "POST", body: formData });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Classification failed");

        currentScanId = data.scan_id;
        currentWasteLabel = data.primary_label;

        document.getElementById("emptyStageCard").style.display = "none";
        document.getElementById("resCategory").textContent = data.primary_label;
        document.getElementById("resPoints").textContent = `+${data.eco_points_awarded} Scan Eco-Points`;
        document.getElementById("resConf").textContent = `${data.confidence}%`;
        document.getElementById("resStream").textContent = data.swm_stream;
        document.getElementById("resEn").textContent = data.guidance_en;
        document.getElementById("resHi").textContent = data.guidance_hi;

        const circ = 201.06;
        const offset = circ - (circ * Math.min(100, Math.max(0, data.confidence))) / 100;
        document.getElementById("confRing").style.strokeDashoffset = offset;

        const chip = document.getElementById("resultStatusChip");
        const confirmAlert = document.getElementById("confirmAlert");
        if (data.requires_user_confirmation) {
            chip.textContent = "Check Closely";
            confirmAlert.style.display = "block";
        } else {
            chip.textContent = "Nice One! Detected";
            confirmAlert.style.display = "none";
        }

        const binBlue = document.getElementById("binBlue");
        const binResidual = document.getElementById("binResidual");
        binBlue.className = "bin-card";
        binResidual.className = "bin-card";
        if (data.primary_label === "trash") {
            binResidual.classList.add("selected-residual");
        } else {
            binBlue.classList.add("selected-blue");
        }

        document.getElementById("resAlts").innerHTML = data.alternatives
            .map(a => `<span class="alt-chip">${a.label} (${a.confidence}%)</span>`)
            .join("");

        document.getElementById("proofScanTag").textContent = `Scan #${currentScanId}`;
        document.getElementById("proofWasteLabel").textContent = currentWasteLabel;
        document.getElementById("proofSection").style.display = "block";
        document.getElementById("gradeResultCard").classList.remove("visible");
        clearProofSelection();

        applyLangVisibility();
        resultWrapper.classList.add("visible");
        setStepper(2);

        renderLocations(data.nearest_locations);
        if (data.dashboard) renderDashboard(data.dashboard);
    } catch (err) {
        if (err.message !== "Unauthorized") {
            alert(err.message || "Could not classify image. Please try another photo.");
        }
    } finally {
        btn.disabled = false;
        loading.style.display = "none";
    }
}

async function refreshNearestLocations() {
    try {
        const params = new URLSearchParams({
            waste_type: currentWasteLabel,
            lat: String(userLat),
            lng: String(userLng)
        });
        const res = await apiFetch(`/api/locations/nearest?${params.toString()}`);
        const data = await res.json();
        renderLocations(data);
    } catch (err) {
        console.error(err);
    }
}

function renderLocations(payload) {
    if (!payload || !payload.locations) return;
    currentLocations = payload.locations;
    if (currentLocations.length > 0) {
        selectedLocation = currentLocations[0];
        updateSelectedCenterBanner();
    }

    const list = document.getElementById("locationsList");
    list.innerHTML = currentLocations.map((loc, idx) => {
        const isSel = selectedLocation && selectedLocation.id === loc.id;
        return `
            <div class="loc-item ${isSel ? 'selected' : ''}" id="loc-card-${idx}">
                <div class="loc-item-top">
                    <div class="loc-name">${idx + 1}. ${escapeHtml(loc.name)}</div>
                    <span class="dist-badge">${loc.distance_km} km • ~${loc.eta_minutes} min</span>
                </div>
                <div class="loc-type-row">
                    <span class="loc-tag">${escapeHtml(loc.type)}</span>
                    ${loc.matches_waste ? `<span class="loc-tag match">✓ Accepts ${escapeHtml(currentWasteLabel)}</span>` : ""}
                    <span class="loc-tag">${escapeHtml(loc.hours)}</span>
                </div>
                <div class="loc-addr">
                    <strong>Address:</strong> ${escapeHtml(loc.address)}<br/>
                    <strong>Method:</strong> ${escapeHtml(loc.decomposition_method)}
                </div>
                <div class="loc-actions">
                    <button class="btn-mini select-btn ${isSel ? 'active' : ''}" type="button" onclick="selectCenter(${idx})">
                        ${isSel ? "✓ Selected for Proof" : "Select This Center"}
                    </button>
                    <a class="btn-mini dir-btn" href="${loc.maps_url}" target="_blank" rel="noopener noreferrer">
                        Directions ↗
                    </a>
                </div>
            </div>
        `;
    }).join("");

    renderLeafletMap(payload.user_location, currentLocations);
}

function selectCenter(idx) {
    const loc = currentLocations[idx];
    if (!loc) return;
    selectedLocation = loc;
    updateSelectedCenterBanner();
    setStepper(3);

    document.querySelectorAll(".loc-item").forEach((el, i) => {
        el.classList.toggle("selected", i === idx);
        const btn = el.querySelector(".select-btn");
        if (btn) {
            btn.classList.toggle("active", i === idx);
            btn.textContent = i === idx ? "✓ Selected for Proof" : "Select This Center";
        }
    });

    if (mapInstance) {
        mapInstance.setView([loc.lat, loc.lng], 14, { animate: true });
    }
}

function updateSelectedCenterBanner() {
    const banner = document.getElementById("selectedCenterBanner");
    if (!selectedLocation) {
        banner.innerHTML = `Selected Center: <strong>None selected</strong> — select one above.`;
        return;
    }
    const bonusNote = selectedLocation.distance_km <= 2.5 ? "+15 Proximity GP" : "+10 Check-In GP";
    banner.innerHTML = `
        Selected Center: <strong>${escapeHtml(selectedLocation.name)}</strong>
        (${selectedLocation.distance_km} km away • <em>${bonusNote}</em>)
    `;
}

function renderLeafletMap(userPos, locations) {
    const container = document.getElementById("mapContainer");
    if (typeof L === "undefined") {
        container.innerHTML = `<div style="padding:20px; text-align:center; font-size:12.5px; color:var(--taupe);">Interactive map unavailable offline. Use the ranked centers and Google Maps directions below.</div>`;
        return;
    }

    if (!mapInstance) {
        mapInstance = L.map("mapContainer").setView([userPos.lat, userPos.lng], 13);
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 18,
            attribution: "&copy; OpenStreetMap"
        }).addTo(mapInstance);
        mapMarkersLayer = L.layerGroup().addTo(mapInstance);
    } else {
        mapMarkersLayer.clearLayers();
    }

    const bounds = [[userPos.lat, userPos.lng]];

    const userMarker = L.circleMarker([userPos.lat, userPos.lng], {
        radius: 8,
        color: "#1D4ED8",
        fillColor: "#3B82F6",
        fillOpacity: 0.95,
        weight: 2.5
    }).bindPopup("<strong>You are here</strong>");
    mapMarkersLayer.addLayer(userMarker);

    locations.forEach((loc, idx) => {
        bounds.push([loc.lat, loc.lng]);
        const m = L.circleMarker([loc.lat, loc.lng], {
            radius: 8,
            color: "#2F3918",
            fillColor: idx === 0 ? "#4EA311" : "#90A73D",
            fillOpacity: 0.95,
            weight: 2
        }).bindPopup(
            `<strong>${idx + 1}. ${escapeHtml(loc.name)}</strong><br/>${loc.distance_km} km • ${escapeHtml(loc.type)}`
        );
        mapMarkersLayer.addLayer(m);
    });

    if (bounds.length > 1) {
        mapInstance.fitBounds(bounds, { padding: [26, 26], maxZoom: 14 });
    } else {
        mapInstance.setView([userPos.lat, userPos.lng], 13);
    }
    setTimeout(() => mapInstance.invalidateSize(), 150);
}

async function submitDecompositionProof() {
    const errBox = document.getElementById("proofErrorBox");
    errBox.style.display = "none";

    if (!currentScanId) {
        errBox.textContent = "Please scan or select a waste item first.";
        errBox.style.display = "block";
        return;
    }
    if (!selectedProofFile) {
        openCamera("proof");
        return;
    }

    const btn = document.getElementById("submitProofBtn");
    btn.disabled = true;
    btn.textContent = "Verifying proof & calculating Grade Points...";

    try {
        const uploadProof = await compressImageFile(selectedProofFile, 640, 0.85);
        const fd = new FormData();
        fd.append("scan_id", String(currentScanId));
        fd.append("location_id", selectedLocation ? selectedLocation.id : "ward-blue-1");
        fd.append("location_name", selectedLocation ? selectedLocation.name : "Nearest SWM 2026 Bin");
        fd.append("location_type", selectedLocation ? selectedLocation.type : "Municipal Bin");
        if (selectedLocation && selectedLocation.distance_km !== undefined) {
            fd.append("distance_km", String(selectedLocation.distance_km));
        }
        fd.append("user_lat", String(userLat));
        fd.append("user_lng", String(userLng));
        fd.append("notes", document.getElementById("proofNotes").value.trim());
        fd.append("capture_mode", proofCaptureMode);
        fd.append("proof_file", uploadProof);

        const res = await apiFetch("/api/decompositions/submit", { method: "POST", body: fd });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Proof verification failed");

        document.getElementById("gradeHeadline").textContent = `+${data.grade_points_awarded} Grade Points Awarded! (${data.score}/100)`;
        document.getElementById("gradeFeedback").textContent = langMode === "hi" ? data.feedback_hi : data.feedback_en;
        document.getElementById("gradeLetter").textContent = data.letter_grade;
        document.getElementById("gradeGpaTag").textContent = `${data.gpa_value.toFixed(1)} GPA`;

        const bd = data.breakdown;
        document.getElementById("gradeBreakdownGrid").innerHTML = `
            <div class="bd-pill"><strong>+${bd.base_disposal} pts</strong>Verified Disposal</div>
            <div class="bd-pill"><strong>+${bd.unique_proof} pts</strong>Unique Proof Photo</div>
            <div class="bd-pill"><strong>+${bd.live_camera} pts</strong>Live System Camera</div>
            <div class="bd-pill"><strong>+${bd.photo_clarity} pts</strong>Clarity &amp; Lighting</div>
            <div class="bd-pill"><strong>+${bd.location_checkin} pts</strong>Location Check-In</div>
            <div class="bd-pill"><strong>+${bd.stream_alignment} pts</strong>SWM Stream Match</div>
        `;

        document.getElementById("proofSection").style.display = "none";
        document.getElementById("gradeResultCard").classList.add("visible");
        setStepper(4);

        if (data.dashboard) renderDashboard(data.dashboard);
    } catch (err) {
        errBox.textContent = err.message || "Could not verify decomposition photo.";
        errBox.style.display = "block";
    } finally {
        btn.disabled = false;
        btn.textContent = "Verify Decomposition & Claim Grade Points";
    }
}

function resumePendingScan(scanId, wasteLabel, swmStream) {
    currentScanId = scanId;
    currentWasteLabel = wasteLabel;
    switchTab("scan");
    document.getElementById("emptyStageCard").style.display = "none";
    document.getElementById("resCategory").textContent = wasteLabel;
    document.getElementById("resPoints").textContent = "Pending Decomposition Proof";
    document.getElementById("resConf").textContent = "Saved";
    document.getElementById("resStream").textContent = swmStream;
    document.getElementById("proofScanTag").textContent = `Scan #${scanId}`;
    document.getElementById("proofWasteLabel").textContent = wasteLabel;
    document.getElementById("proofSection").style.display = "block";
    document.getElementById("gradeResultCard").classList.remove("visible");
    document.getElementById("resultWrapper").classList.add("visible");
    clearProofSelection();
    setStepper(2);
    refreshNearestLocations();
}

function renderDashboard(dash) {
    if (!dash || !dash.user) return;
    const u = dash.user;
    const s = dash.stats;

    document.getElementById("topUserName").textContent = u.full_name.split(" ")[0];
    document.getElementById("topGradeBadge").textContent = u.current_grade === "Unrated" ? "New" : `Grade ${u.current_grade}`;
    document.getElementById("topGradePoints").textContent = u.total_grade_points;

    document.getElementById("progGradePoints").textContent = u.total_grade_points;
    document.getElementById("progRank").textContent = u.rank;
    document.getElementById("progLetterGrade").textContent = u.current_grade === "Unrated" ? "-" : u.current_grade;
    document.getElementById("progGpaVal").textContent = `${Number(u.eco_gpa).toFixed(1)} GPA`;

    document.getElementById("progRecPct").textContent = `${s.recyclable_share}%`;
    const circ = 201.06;
    document.getElementById("recRing").style.strokeDashoffset = circ - (circ * s.recyclable_share) / 100;

    document.getElementById("progDecompCount").textContent = s.decompositions_verified;
    document.getElementById("progScanCount").textContent = s.total_scans;
    document.getElementById("progEcoPoints").textContent = u.eco_points;
    document.getElementById("progPendingCount").textContent = s.pending_decompositions;

    // Set default city dropdown on first load if matching
    const citySel = document.getElementById("citySelect");
    if (u.city && CITY_COORDS[u.city] && !currentScanId) {
        citySel.value = u.city;
        userLat = CITY_COORDS[u.city][0];
        userLng = CITY_COORDS[u.city][1];
        document.getElementById("locStatus").textContent = `Using city coordinates: ${u.city} (${userLat.toFixed(4)}, ${userLng.toFixed(4)})`;
    }

    const histList = document.getElementById("historyList");
    if (!dash.scans.length) {
        histList.innerHTML = `<div class="history-item"><div class="history-left"><strong>No scans yet</strong><span>Scan your first waste item and upload decomposition proof to earn Grade Points!</span></div></div>`;
    } else {
        histList.innerHTML = dash.scans.map(item => {
            if (item.status === "decomposed") {
                return `
                    <div class="history-item">
                        <div class="history-left">
                            <strong>${escapeHtml(item.primary_label)} (${item.confidence}%)</strong>
                            <span>📍 ${escapeHtml(item.location_name || "Eco Center")} • Score ${item.decomp_score}/100</span>
                        </div>
                        <span class="history-grade">Grade ${escapeHtml(item.letter_grade)} • +${item.grade_points_awarded} GP</span>
                    </div>
                `;
            }
            return `
                <div class="history-item">
                    <div class="history-left">
                        <strong>${escapeHtml(item.primary_label)} (${item.confidence}%)</strong>
                        <span>${escapeHtml(item.swm_stream)} • Proof Pending</span>
                    </div>
                    <button class="btn-mini select-btn" type="button" onclick="resumePendingScan(${item.id}, '${escapeHtml(item.primary_label)}', '${escapeHtml(item.swm_stream)}')">
                        Upload Proof
                    </button>
                </div>
            `;
        }).join("");
    }

    const lbList = document.getElementById("leaderboardList");
    lbList.innerHTML = dash.leaderboard.map((row, idx) => {
        const isMe = row.id === u.id;
        return `
            <div class="history-item" style="${isMe ? 'background:#ECFCCB; border-color:var(--leaf);' : ''}">
                <div class="history-left">
                    <strong>#${idx + 1} ${escapeHtml(row.full_name)} ${isMe ? '(You)' : ''}</strong>
                    <span>@${escapeHtml(row.username)} • ${escapeHtml(row.city || 'India')} • GPA ${Number(row.eco_gpa).toFixed(1)}</span>
                </div>
                <span class="history-pts">${row.current_grade === 'Unrated' ? 'New' : 'Grade ' + row.current_grade} • ${row.total_grade_points} GP</span>
            </div>
        `;
    }).join("");
}

function renderGuide(cat) {
    activeGuide = cat;
    const tabs = Object.keys(GUIDE_DATA);
    document.getElementById("guideTabs").innerHTML = tabs
        .map(k => `<button class="cat-tab ${k === cat ? 'active' : ''}" onclick="renderGuide('${k}')">${k}</button>`)
        .join("");

    const g = GUIDE_DATA[cat];
    document.getElementById("guideCallout").innerHTML = `
        <h3>Small Actions. Big Planet Impact</h3>
        <p style="font-size:13px; line-height:1.45; opacity:0.95;">${g.fact}</p>
        <div class="impact-stats">
            ${g.stats.map(s => `<div class="impact-stat"><strong>${s[0]}</strong><span>${s[1]}</span></div>`).join("")}
        </div>
    `;

    document.getElementById("guideTiles").innerHTML = g.items
        .map(it => `<div class="item-tile"><span class="tile-emoji">${it[0]}</span><span>${it[1]}</span></div>`)
        .join("");

    document.getElementById("guideRuleCard").innerHTML = `
        <div class="detail-header">
            <h3 style="text-transform:capitalize;">${cat} Disposal Rule</h3>
            <span class="stream-pill">${g.bin}</span>
        </div>
        <div class="guidance-block"><strong>English</strong>${g.en}</div>
        <div class="guidance-block" style="margin-bottom:0;"><strong>हिन्दी</strong>${g.hi}</div>
    `;
}

async function logoutUser() {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
    localStorage.removeItem("ecosmart_token");
    window.location.href = "/login";
}

function escapeHtml(str) {
    return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

async function bootstrap() {
    renderGuide(activeGuide);
    setStepper(1);
    try {
        const res = await apiFetch("/api/auth/me");
        const dash = await res.json();
        renderDashboard(dash);
    } catch (err) {
        console.error("Auth check failed:", err);
    }
}

bootstrap();
