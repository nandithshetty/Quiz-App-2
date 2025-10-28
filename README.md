# YouTube Quiz Generator

Generate multiple-choice quizzes from YouTube videos. The backend extracts the transcript and asks Google Gemini to create a quiz; the frontend displays it nicely.

## Features
- FastAPI backend with `/quiz/generate` endpoint
- Transcript extraction via `youtube-transcript-api`
- Quiz generation using Gemini (gemini-1.5-flash)
- Streamlit UI to paste a URL, view transcript, and download the quiz

## Project Structure
```
 youtube-quiz-generator/
 	├── app/
 	│   ├── main.py                 # FastAPI entry
 	│   ├── config.py               # .env loading
 	│   ├── routes/
 	│   │   └── quiz_routes.py      # /quiz/generate
 	│   ├── services/
 	│   │   ├── youtube_service.py  # Transcript extraction
 	│   │   ├── text_service.py     # Cleanup/truncation
 	│   │   └── gemini_service.py   # Gemini call
 	│   └── utils/
 	│       └── helpers.py          # URL parsing helpers
 	├── ui/
 	│   └── streamlit_app.py        # Streamlit frontend
 	├── run.py                      # Launch FastAPI with reload
 	├── requirements.txt
 	├── .env                        # Put GEMINI_API_KEY here (not committed)
 	└── .gitignore
```

## Prerequisites
- Python 3.10+
- A Google Gemini API key (set `GEMINI_API_KEY`)

## Setup
```bash
# From the project root (where requirements.txt lives)
python -m venv .venv
source .venv/bin/activate  # on Linux/macOS
# On Windows: .venv\\Scripts\\activate
pip install -r requirements.txt

# Configure environment
cp .env .env.example  # optional backup; ensure .env contains your key
# Edit .env to set GEMINI_API_KEY=your_key_here
```

## Run the Backend (FastAPI)
```bash
python run.py
```
Server starts at http://localhost:8000

Health check:
```bash
curl http://localhost:8000/
```

Generate a quiz:
```bash
curl -s -X POST http://localhost:8000/quiz/generate \
  -H 'Content-Type: application/json' \
  -d '{"youtube_url":"https://www.youtube.com/watch?v=dQw4w9WgXcQ","num_questions":5}'
```

## Run the Frontend (Streamlit)
```bash
streamlit run ui/streamlit_app.py
```
The app opens at http://localhost:8501

- Backend URL defaults to `http://localhost:8000`. You can change it in the sidebar.
- Paste a YouTube URL, click "Generate Quiz".

## Notes
- Some videos do not have transcripts available; the backend will return 400.
- Gemini model can be customized via `GEMINI_MODEL` in `.env` (defaults to `gemini-1.5-flash`).
- For production, restrict CORS and avoid returning transcripts unless needed.

## Security
Do not commit your `.env`. The example curl above does not contain real keys. If you share curl examples for Gemini directly, never include actual secrets in headers or payloads.

## License
MIT
# Quiz-App-2
