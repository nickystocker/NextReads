# NextReads

NextReads is a Streamlit app that recommends what to read next from a Goodreads export.

## Setup

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Create a local `.env` file from the example:

```bash
cp .env.example .env
```

Then edit `.env` and add your OpenAI API key:

```bash
OPENAI_API_KEY=your-api-key
OPENAI_MODEL=gpt-5.4-mini
```

The app loads `.env` automatically. `.env` is ignored by git so your API key stays local.

Run the app:

```bash
streamlit run app.py
```

## Goodreads Data

Upload a Goodreads `.csv` export or an `.xlsx` file. Apple Numbers files should be exported to CSV or Excel before upload.

Only rows where `Exclusive Shelf` equals `read` are used to build the recommendation context.
