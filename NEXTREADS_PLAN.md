# NextReads Streamlit App Plan

## Summary
Build a new Streamlit web app named **NextReads** that helps a user choose their next book from Goodreads history. The app will support direct CSV/XLSX uploads, guide users to convert Apple Numbers files to CSV/XLSX, collect next-read preferences, call the OpenAI Responses API, and show one rich recommendation plus two clickable alternates.

## Key Changes
- Create a Streamlit app entrypoint, likely `app.py`, plus `requirements.txt` and a short `README.md`.
- Add upload handling for `.csv` and `.xlsx` using `pandas` and `openpyxl`.
- Detect unsupported `.numbers`/renamed archive uploads and show conversion instructions instead of trying brittle server-side parsing.
- Add UI sections:
  - How to download Goodreads data.
  - Upload Goodreads export.
  - Enter next-read preferences with free text plus optional filters: genre, mood, length, fiction/nonfiction, and books/authors/themes to avoid.
  - Recommendation result area with regenerate action.
- Configure OpenAI via environment/secrets only:
  - Required: `OPENAI_API_KEY`
  - Optional: `OPENAI_MODEL`, defaulting to `gpt-5.4-mini`
- Use OpenAI's Responses API, consistent with current docs recommending Responses for new projects: https://platform.openai.com/docs/guides/responses-vs-chat-completions and model guidance from https://developers.openai.com/api/docs/models.

## Recommendation Behavior
- Parse Goodreads fields when present, prioritizing title, author, rating, `Exclusive Shelf`, shelves, date read, date added, and user review.
- Only include previously read Goodreads books in the recommendation context, defined as rows where `Exclusive Shelf` equals `read`.
- Build a curated reading profile locally:
  - Highly rated books and positive review signals.
  - Low-rated books and negative review signals.
  - Recent reads and recurring authors/genres/shelves.
  - Exclude all rows where `Exclusive Shelf` is not `read` from the recommendation context.
- Prompt the model to use:
  - The user's past books, ratings, and reviews.
  - The user's current preference input and filters when provided; these fields are optional and must not be required to generate a recommendation.
  - The model's built-in knowledge of broader reader consensus and popular reception, without live web search.
- Return structured recommendation data:
  - Primary rich pick: title, author, concise synopsis, why it fits, past-read influences, possible caveats, and confidence.
  - Two alternate picks with short summaries.
  - Clicking an alternate expands or reruns detail generation for that alternate.
- Store recommended titles in `st.session_state`; regeneration must exclude all titles already recommended during the current browser session.

## Test Plan
- Upload tests:
  - Valid Goodreads-style CSV parses and displays a preview/summary.
  - Valid XLSX parses and displays a preview/summary.
  - Renamed archive or Numbers-style file shows conversion guidance.
  - Missing expected columns produces a clear, recoverable warning.
- Recommendation tests:
  - Missing `OPENAI_API_KEY` shows setup guidance and does not crash.
  - Recommendation context includes only Goodreads rows where `Exclusive Shelf` equals `read`.
  - Prompt construction includes user ratings/reviews and preference filters.
  - Blank preference input and filters still allow recommendation generation from Goodreads history.
  - Regenerate excludes prior session recommendations.
  - Alternate-click flow shows rich details for the selected alternate.
- UI checks:
  - App loads with all required sections visible.
  - Empty upload, empty preference text, API errors, and malformed files are handled gracefully.

## Assumptions
- The first version is local/developer-oriented Streamlit, not a deployed multi-user service.
- OpenAI knowledge is acceptable for external reader consensus; no live web search or separate review API will be added.
- Apple Numbers files are supported through clear conversion guidance, not native parsing.
- The sample `goodreads_library_export.csv` currently in the repo is a true Goodreads-style CSV and should be used as the baseline upload example for development and testing.
