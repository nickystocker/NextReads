import json
import os
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()

APP_TITLE = "NextReads"
DEFAULT_MODEL = "gpt-5.4-mini"
REQUIRED_COLUMNS = {"Title", "Author", "Exclusive Shelf"}
READ_SHELF = "read"
SAMPLE_LIBRARY_PATH = Path("goodreads_library_export.csv")
MAX_RECOMMENDATION_ATTEMPTS = 3


RECOMMENDATION_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["primary", "alternates"],
    "properties": {
        "primary": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "title",
                "author",
                "genre",
                "synopsis",
                "why_it_fits",
                "past_read_influences",
                "caveats",
                "confidence",
            ],
            "properties": {
                "title": {"type": "string"},
                "author": {"type": "string"},
                "genre": {"type": "string"},
                "synopsis": {"type": "string"},
                "why_it_fits": {"type": "string"},
                "past_read_influences": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 5,
                },
                "caveats": {"type": "string"},
                "confidence": {"type": "string"},
            },
        },
        "alternates": {
            "type": "array",
            "minItems": 2,
            "maxItems": 2,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "title",
                    "author",
                    "genre",
                    "short_reason",
                    "synopsis",
                    "why_it_fits",
                    "past_read_influences",
                    "caveats",
                    "confidence",
                ],
                "properties": {
                    "title": {"type": "string"},
                    "author": {"type": "string"},
                    "genre": {"type": "string"},
                    "short_reason": {"type": "string"},
                    "synopsis": {"type": "string"},
                    "why_it_fits": {"type": "string"},
                    "past_read_influences": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "maxItems": 5,
                    },
                    "caveats": {"type": "string"},
                    "confidence": {"type": "string"},
                },
            },
        },
    },
}


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    initialize_session_state()
    inject_styles()

    st.title(APP_TITLE)
    st.caption("Upload your Goodreads history and get a recommendation tuned to what you actually read.")

    read_books: Optional[pd.DataFrame] = None
    dataframe: Optional[pd.DataFrame] = None

    uploaded_file, use_sample = render_upload_section()

    if use_sample:
        dataframe, error = load_sample_library()
        if error:
            st.error(error)
    elif uploaded_file is not None:
        dataframe, error = load_library(uploaded_file)
        if error:
            st.error(error)
            render_numbers_conversion_help()

    if dataframe is not None:
        read_books = normalize_and_filter_read_books(dataframe)

    render_stepper(read_books)
    if dataframe is not None and read_books is not None:
        render_library_summary(dataframe, read_books)

    preferences = render_preference_section()
    render_recommendation_section(read_books, preferences)


def initialize_session_state() -> None:
    defaults = {
        "recommendation": None,
        "recommended_titles": [],
        "selected_book": None,
        "use_sample_data": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def inject_styles() -> None:
    st.markdown(
        """
        <style>
        .section-note {
            color: #4b5563;
            font-size: 0.95rem;
            margin-top: -0.5rem;
        }
        .step-row {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.75rem;
            margin: 1rem 0 1.25rem;
        }
        .step-box {
            border: 1px solid #d1d5db;
            border-radius: 8px;
            padding: 0.8rem 0.9rem;
            background: #ffffff;
        }
        .step-box.done {
            border-color: #15803d;
            background: #f0fdf4;
        }
        .step-label {
            font-weight: 700;
            margin-bottom: 0.2rem;
        }
        .step-copy {
            color: #4b5563;
            font-size: 0.9rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_stepper(read_books: Optional[pd.DataFrame]) -> None:
    upload_done = read_books is not None and not read_books.empty
    recommendation_done = bool(st.session_state.recommendation)

    steps = [
        ("1. Upload", "Goodreads CSV or XLSX", upload_done),
        ("2. Preferences", "Optional reading mood and filters", True),
        ("3. Recommend", "Generate your next read", recommendation_done),
    ]
    markup = ['<div class="step-row">']
    for label, copy, done in steps:
        class_name = "step-box done" if done else "step-box"
        markup.append(
            f'<div class="{class_name}"><div class="step-label">{label}</div>'
            f'<div class="step-copy">{copy}</div></div>'
        )
    markup.append("</div>")
    st.markdown("".join(markup), unsafe_allow_html=True)


def render_download_instructions() -> None:
    with st.expander("Need help finding your Goodreads export?"):
        st.markdown(
            """
            Goodreads exports are available from your library import/export page.

            1. Open Goodreads in a browser and go to **My Books**.
            2. Choose **Import and export** from the left-side tools.
            3. Select **Export Library**.
            4. Download the generated `.csv` file when Goodreads finishes preparing it.

            If your data is in Apple Numbers, open it in Numbers and choose
            **File > Export To > CSV** or **Excel** before uploading it here.
            """
        )


def render_upload_section() -> Tuple[Optional[Any], bool]:
    st.header("Upload your Goodreads data")

    upload_col, sample_col = st.columns([2, 1])
    with upload_col:
        uploaded_file = st.file_uploader(
            "Upload a Goodreads CSV or XLSX file",
            type=["csv", "xlsx"],
            help="Apple Numbers files should be exported to CSV or Excel before upload.",
        )
        if uploaded_file is not None:
            st.session_state.use_sample_data = False
    with sample_col:
        st.write("")
        st.write("")
        if st.button(
            "Try sample data",
            use_container_width=True,
            disabled=not SAMPLE_LIBRARY_PATH.exists(),
        ):
            st.session_state.use_sample_data = True
            st.session_state.recommendation = None
            st.session_state.recommended_titles = []
            st.session_state.selected_book = None
        if not SAMPLE_LIBRARY_PATH.exists():
            st.caption("Sample CSV not found.")

    render_download_instructions()
    return uploaded_file, st.session_state.use_sample_data and uploaded_file is None


def load_sample_library() -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    try:
        return pd.read_csv(SAMPLE_LIBRARY_PATH), None
    except Exception as exc:
        return None, f"Could not read the sample Goodreads CSV: {exc}"


def load_library(uploaded_file: Any) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    filename = uploaded_file.name.lower()
    raw_bytes = uploaded_file.getvalue()

    if filename.endswith(".csv") and raw_bytes.startswith(b"PK"):
        return (
            None,
            "This file looks like a spreadsheet archive rather than a plain CSV. "
            "Please export it from Numbers or Excel as CSV/XLSX and upload that file.",
        )

    try:
        if filename.endswith(".csv"):
            return pd.read_csv(BytesIO(raw_bytes)), None
        if filename.endswith(".xlsx"):
            return pd.read_excel(BytesIO(raw_bytes), engine="openpyxl"), None
    except Exception as exc:
        return None, f"Could not read the uploaded file: {exc}"

    return None, "Unsupported file type. Please upload a CSV or XLSX export."


def render_numbers_conversion_help() -> None:
    with st.expander("Convert Apple Numbers files"):
        st.markdown(
            """
            To convert a Numbers file:

            1. Open the file in Apple Numbers.
            2. Choose **File > Export To**.
            3. Pick **CSV** or **Excel**.
            4. Upload the exported file here.
            """
        )


def normalize_and_filter_read_books(dataframe: pd.DataFrame) -> pd.DataFrame:
    missing_columns = REQUIRED_COLUMNS.difference(dataframe.columns)
    if missing_columns:
        st.warning(
            "The upload is missing expected Goodreads columns: "
            + ", ".join(sorted(missing_columns))
            + ". Recommendations may be less accurate."
        )

    if "Exclusive Shelf" not in dataframe.columns:
        return dataframe.iloc[0:0].copy()

    normalized = dataframe.copy()
    normalized["Exclusive Shelf"] = normalized["Exclusive Shelf"].fillna("").astype(str)
    read_books = normalized[
        normalized["Exclusive Shelf"].str.strip().str.lower() == READ_SHELF
    ].copy()

    if "My Rating" in read_books.columns:
        read_books["My Rating"] = pd.to_numeric(read_books["My Rating"], errors="coerce").fillna(0)

    for date_column in ["Date Read", "Date Added"]:
        if date_column in read_books.columns:
            read_books[date_column] = pd.to_datetime(read_books[date_column], errors="coerce")

    return read_books


def render_library_summary(dataframe: pd.DataFrame, read_books: pd.DataFrame) -> None:
    total_count = len(dataframe)
    read_count = len(read_books)

    st.success(f"Found {read_count:,} books from your read shelf.")

    if read_books.empty:
        st.warning("No rows with `Exclusive Shelf` equal to `read` were found.")
        return

    preview_columns = [
        column
        for column in ["Title", "Author", "My Rating", "Date Read", "Bookshelves", "My Review"]
        if column in read_books.columns
    ]
    with st.expander("Preview read books used for recommendations"):
        st.dataframe(read_books[preview_columns].head(25), use_container_width=True)


def render_preference_section() -> Dict[str, str]:
    st.header("Optional preferences")
    st.caption("Leave this blank and NextReads will recommend from your reading history.")

    with st.container(border=True):
        preference_text = st.text_area(
            "Current preference",
            placeholder="For example: literary fiction with momentum, something hopeful, or a fantasy series that does not drag.",
            height=120,
        )

        col1, col2 = st.columns(2)
        with col1:
            genre = st.text_input("Genre or category", placeholder="Mystery, memoir, romantasy...")
            mood = st.text_input("Mood", placeholder="Cozy, sharp, dark, funny...")
            length = st.selectbox(
                "Preferred length",
                ["No preference", "Short", "Medium", "Long", "Epic"],
            )
        with col2:
            fiction = st.selectbox(
                "Fiction/nonfiction",
                ["No preference", "Fiction", "Nonfiction"],
            )
            avoid = st.text_area(
                "Avoid",
                placeholder="Books, authors, tropes, topics, or styles to avoid.",
                height=103,
            )

    return {
        "preference_text": preference_text.strip(),
        "genre": genre.strip(),
        "mood": mood.strip(),
        "length": "" if length == "No preference" else length,
        "fiction": "" if fiction == "No preference" else fiction,
        "avoid": avoid.strip(),
    }


def render_recommendation_section(
    read_books: Optional[pd.DataFrame], preferences: Dict[str, str]
) -> None:
    st.header("Your recommendation")

    if read_books is None:
        with st.container(border=True):
            st.subheader("Your recommendation will appear here")
            st.write("Upload your Goodreads export or try the sample data to get started.")
        return

    if read_books.empty:
        st.warning("A recommendation needs at least one uploaded row where `Exclusive Shelf` is `read`.")
        return

    api_key = get_api_key()
    if not api_key:
        st.warning("Add `OPENAI_API_KEY` to your local `.env` file to generate recommendations.")
        st.code(
            'OPENAI_API_KEY=your-api-key\nOPENAI_MODEL=gpt-5.4-mini',
            language="bash",
        )
        return

    if st.session_state.recommendation:
        generate_clicked = False
        regenerate_clicked = st.button(
            "Regenerate without previous picks",
            type="primary",
            use_container_width=True,
        )
    else:
        generate_clicked = st.button(
            "Generate recommendation",
            type="primary",
            use_container_width=True,
        )
        regenerate_clicked = False

    if generate_clicked or regenerate_clicked:
        with st.spinner("Finding your next read..."):
            recommendation, error = generate_recommendation(read_books, preferences, api_key)
        if error:
            st.error(error)
        elif recommendation:
            remember_recommendations(recommendation)
            st.session_state.recommendation = recommendation
            st.session_state.selected_book = recommendation["primary"]

    if st.session_state.recommendation:
        render_recommendation(st.session_state.recommendation)


def get_api_key() -> Optional[str]:
    env_key = os.getenv("OPENAI_API_KEY")
    if env_key:
        return env_key

    try:
        return st.secrets.get("OPENAI_API_KEY")
    except Exception:
        return None


def get_model_name() -> str:
    env_model = os.getenv("OPENAI_MODEL")
    if env_model:
        return env_model

    try:
        return st.secrets.get("OPENAI_MODEL", DEFAULT_MODEL)
    except Exception:
        return DEFAULT_MODEL


def generate_recommendation(
    read_books: pd.DataFrame, preferences: Dict[str, str], api_key: str
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    client = OpenAI(api_key=api_key)
    profile = build_reading_profile(read_books)
    already_recommended = list(st.session_state.recommended_titles)
    rejected_titles: List[str] = []

    system_prompt = (
        "You are NextReads, a thoughtful book recommendation expert. Recommend books the user "
        "has not already read. Never recommend any title from the user's uploaded Goodreads read "
        "shelf, even if it is a strong taste match. Only recommend books whose known or commonly "
        "listed Goodreads average rating is greater than 3.9 stars. Use only the provided Goodreads "
        "rows where Exclusive Shelf is read as the user's reading history. Use the model's general "
        "knowledge of reader consensus and popular reception, but do not claim to have performed "
        "live web search. Return valid JSON matching the provided schema."
    )

    for _ in range(MAX_RECOMMENDATION_ATTEMPTS):
        user_prompt = {
            "task": "Recommend one primary next book and two alternate books.",
            "rules": [
                "The primary recommendation and both alternate recommendations must all be unread books.",
                "The primary recommendation and both alternate recommendations must all have Goodreads average ratings greater than 3.9 stars.",
                "Include the most useful genre or category for each recommended book.",
                "Do not recommend any book title in already_recommended_titles.",
                "Do not recommend any book title in retry_excluded_titles.",
                "Do not recommend any book title in already_read_titles.",
                "Do not recommend books from reading_profile.read_book_titles.",
                "Current preference input and filters are optional; if blank, infer taste from reading history.",
                "Ground the rationale in the user's ratings, reviews, shelves, and broader book consensus.",
            ],
            "preferences": preferences,
            "already_recommended_titles": already_recommended,
            "retry_excluded_titles": rejected_titles,
            "already_read_titles": profile["read_book_titles"],
            "reading_profile": profile,
        }

        try:
            response = client.responses.create(
                model=get_model_name(),
                input=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
                ],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "nextreads_recommendation",
                        "schema": RECOMMENDATION_SCHEMA,
                        "strict": True,
                    }
                },
            )
        except Exception as exc:
            return None, f"OpenAI request failed: {exc}"

        try:
            recommendation = json.loads(response.output_text)
        except Exception as exc:
            return None, f"Could not parse the model response: {exc}"

        read_matches = find_already_read_recommendations(
            recommendation,
            profile["read_book_titles"],
        )
        if not read_matches:
            return recommendation, None

        for title in read_matches:
            if title not in rejected_titles:
                rejected_titles.append(title)

    return None, "Could not find a fresh unread recommendation. Please try again."


def find_already_read_recommendations(
    recommendation: Dict[str, Any], already_read_titles: List[str]
) -> List[str]:
    read_title_keys = {normalize_title(title) for title in already_read_titles if title}
    recommended_books = [recommendation.get("primary", {})] + recommendation.get("alternates", [])
    matches = []

    for book in recommended_books:
        title = clean_text(book.get("title"))
        if normalize_title(title) in read_title_keys:
            matches.append(title)

    return matches


def normalize_title(title: str) -> str:
    return " ".join(title.lower().split())


def build_reading_profile(read_books: pd.DataFrame) -> Dict[str, Any]:
    compact_books = [compact_book(row) for _, row in read_books.iterrows()]
    compact_books = [book for book in compact_books if book.get("title")]

    high_rated = sorted(
        [book for book in compact_books if book.get("rating", 0) >= 4],
        key=lambda book: book.get("rating", 0),
        reverse=True,
    )[:30]
    low_rated = sorted(
        [book for book in compact_books if 0 < book.get("rating", 0) <= 2],
        key=lambda book: book.get("rating", 0),
    )[:20]
    reviewed = [book for book in compact_books if book.get("review")][:30]
    recent = sorted(
        compact_books,
        key=lambda book: book.get("date_sort") or "",
        reverse=True,
    )[:30]

    return {
        "read_book_count": len(compact_books),
        "read_book_titles": [book["title"] for book in compact_books],
        "highly_rated_books": strip_sort_keys(high_rated),
        "low_rated_books": strip_sort_keys(low_rated),
        "reviewed_books": strip_sort_keys(reviewed),
        "recent_reads": strip_sort_keys(recent),
    }


def compact_book(row: pd.Series) -> Dict[str, Any]:
    rating = row.get("My Rating", 0)
    try:
        rating_value = int(rating)
    except Exception:
        rating_value = 0

    date_read = format_date(row.get("Date Read"))
    date_added = format_date(row.get("Date Added"))

    return {
        "title": clean_text(row.get("Title")),
        "author": clean_text(row.get("Author")),
        "rating": rating_value,
        "bookshelves": clean_text(row.get("Bookshelves")),
        "date_read": date_read,
        "date_added": date_added,
        "date_sort": date_read or date_added,
        "review": truncate_text(clean_text(row.get("My Review")), 700),
    }


def clean_text(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def format_date(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


def truncate_text(value: str, max_length: int) -> str:
    if len(value) <= max_length:
        return value
    return value[: max_length - 3].rstrip() + "..."


def strip_sort_keys(books: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    stripped = []
    for book in books:
        clean_book = dict(book)
        clean_book.pop("date_sort", None)
        stripped.append(clean_book)
    return stripped


def remember_recommendations(recommendation: Dict[str, Any]) -> None:
    titles = list(st.session_state.recommended_titles)
    for book in [recommendation.get("primary", {})] + recommendation.get("alternates", []):
        title = clean_text(book.get("title"))
        if title and title.lower() not in [existing.lower() for existing in titles]:
            titles.append(title)
    st.session_state.recommended_titles = titles


def render_recommendation(recommendation: Dict[str, Any]) -> None:
    primary = recommendation["primary"]
    alternates = recommendation.get("alternates", [])

    st.subheader("Primary pick")
    render_rich_book(primary, primary=True)

    if alternates:
        st.subheader("Alternates")
        cols = st.columns(2)
        for index, alternate in enumerate(alternates):
            with cols[index]:
                with st.container(border=True):
                    st.markdown(f"**{alternate['title']}**")
                    st.caption(alternate["author"])
                    st.caption(alternate["genre"])
                    st.write(alternate["short_reason"])
                    if st.button("View details", key=f"alternate_{index}", use_container_width=True):
                        st.session_state.selected_book = alternate

    selected_book = st.session_state.selected_book
    if selected_book and selected_book != primary:
        st.subheader("Selected alternate")
        render_rich_book(selected_book)

    with st.expander("Books already suggested this session"):
        for title in st.session_state.recommended_titles:
            st.write(f"- {title}")

    if st.button("Clear suggestions and start fresh", use_container_width=True):
        st.session_state.recommendation = None
        st.session_state.recommended_titles = []
        st.session_state.selected_book = None
        st.rerun()


def render_rich_book(book: Dict[str, Any], primary: bool = False) -> None:
    with st.container(border=True):
        if primary:
            st.caption("Best match")
        st.markdown(f"### {book['title']}")
        st.caption(book["author"])
        st.caption(book["genre"])
        st.write(book["synopsis"])

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Why this fits you**")
            st.write(book["why_it_fits"])
        with col2:
            st.markdown("**Watch out for**")
            st.write(book["caveats"])

        st.markdown("**Inspired by your reads**")
        for influence in book["past_read_influences"]:
            st.write(f"- {influence}")
        st.caption(f"Confidence: {book['confidence']}")


if __name__ == "__main__":
    main()
