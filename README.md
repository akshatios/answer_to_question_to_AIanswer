# Answer-to-Question AI System

Upload a handwritten exam answer sheet PDF → get a formatted question paper PDF.

## Setup

```bash
# 1. Clone and enter
cd answer-to-question

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY

# 5. Run the server
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## API Usage

### Upload a PDF
```bash
curl -X POST http://localhost:8000/api/v1/upload-pdf \
  -F "file=@answer_sheet.pdf"
```
Returns: `{ "job_id": "...", "status_url": "/api/v1/status/..." }`

### Check Status
```bash
curl http://localhost:8000/api/v1/status/<job_id>
```

### Download Result
```bash
curl -O http://localhost:8000/api/v1/download/<job_id>
```

## Interactive Docs
Open: http://localhost:8000/docs

## Run Tests
```bash
pytest tests/ -v
```

## Project Structure
```
answer-to-question/
├── main.py                     # FastAPI app entry point
├── api/routes/
│   ├── upload.py               # POST /upload-pdf, GET /download/{id}
│   └── status.py               # GET /status/{id}
├── core/
│   ├── pipeline.py             # Orchestrates all steps
│   ├── pdf_to_images.py        # PDF → page images (pymupdf)
│   ├── vision_extractor.py     # GPT-5.4 vision OCR
│   ├── answer_parser.py        # Parse answer blocks
│   ├── question_generator.py   # LangChain question generation
│   └── pdf_creator.py          # Build output PDF (ReportLab)
├── models/schemas.py           # Pydantic models
├── utils/
│   ├── job_store.py            # In-memory job tracker
│   └── logger.py               # Logging setup
└── tests/test_pipeline.py      # Pytest test suite
```
