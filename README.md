# AI-Enabled Multimodal Smart Bookstore

An AI-enabled, multimodal bookstore application built for our Software Engineering course at The City College of New York (CCNY). The platform combines role-based book purchasing, catalog management, biometric authentication, image-based book search, and a local LLM/RAG assistant for store inquiries and chapter-grounded book Q&A.

---

## Team & Responsibilities

| Team Member | Module |
|---|---|
| **Alyssa Johnson** | Frontend UI & System Integration (`app/`) |
| **Christopher Persaud** | Face/voice login & Picture Search (`ai/`) |
| **Sahadat Amzad** | Backend Accounts, Purchases & Finance Reporting (`core/`) |
| **Jin Chao** | Backend Catalog, Ratings & Admin Lists (`catalog/`) |
| **Jessica Barrera Saguay** | LLM/RAG Chat Assistant, Book Q&A & Documentation (`llm/`, `rag_docs/`) |

---

## Key Features

* **Role-Based Access Control:** Supports Visitor (`VS`), Regular Customer (`RC`), VIP Customer (`VC`), and Super User (`SU`) roles with tailored permissions and chat styles.
* **Store Chat Assistant (UC-09):** Uses `all-MiniLM-L6-v2` embeddings and cosine similarity (threshold `0.25`) to route store/team questions to `[RAG]` (`rag_docs/`) and general questions to `[LLM]` (local Ollama `gemma2:2b`).
* **SU-Only Finance Reporting (UC-09):** Blocks financial queries for `VS`, `RC`, and `VC` users and serves live purchase/revenue summaries exclusively to `SU` users.
* **Chapter-Grounded Book Q&A (UC-14):** Splits owned books by chapter, caches embeddings in `book_index/`, cites chapters in answers, enforces spoiler protection, and provides deeper responses for `VC` members.
* **Multimodal & Core Storefront:** Includes biometric login, picture-based book search, catalog browsing, ratings, purchasing with VIP discounts, and admin management.

---

## Prerequisites

* **Python 3.10+**
* **Ollama** installed locally ([ollama.com](https://ollama.com))
- The `gemma2:2b` model pulled locally:
  ```bash
  ollama pull gemma2:2b
  ```

---

## Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/chrisp4713/AI-Enabled-Multimodal-Smart-Bookstore.git
   cd AI-Enabled-Multimodal-Smart-Bookstore
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   # macOS / Linux
   source venv/bin/activate
   # Windows
   venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   pip install facenet-pytorch --no-deps
   ```

---

## Running the App

1. **Start the local Ollama service** (if it is not already running in the background):
   ```bash
   ollama serve
   ```

2. **Launch the application:**
   ```bash
   python main.py
   ```

## Face Login Setup

The demo accounts in `data/users.json` (`manager` = store manager, `vip_vera` = VIP customer, `reader_ray` = customer) start without a saved face. New customers register a face on the **Register** tab, but the registration screen only creates *new* accounts, so a face can't be attached to the manager's account from the app. Give an existing account a face once, from a terminal on the store's computer:

```bash
python scripts/enroll_face.py manager
python scripts/enroll_face.py vip_vera
python scripts/enroll_face.py reader_ray
```

Add `--camera 1` to use another camera, or `--replace` to retake a saved face. Faces are saved in `biometrics/`, which is never committed.

**If face login can't find your face,** check what the camera captures:

```bash
python scripts/camera_debug.py
```

It saves 5 photos to `debug_frames/` and prints each photo's brightness, the number of faces found, and why a photo would be rejected. Black photos mean a camera problem (privacy shutter, or another app using the camera). Normal photos with 0 faces mean the face detector: without `models/yolov8n-face.pt`, the older OpenCV detector is used, which needs a straight-on face in even light. Face login also needs OpenCV 4 (`pip install "opencv-python<5"`).
