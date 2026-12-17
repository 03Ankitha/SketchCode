
"""
CodeDoodle: photograph a hand-drawn diagram, get code you can run.

Run with:
    streamlit run streamlit_app.py
"""

import os
import sys
import time
import subprocess
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------
# Project setup
# ---------------------------------------------------------

CURRENT_DIR = Path(__file__).resolve().parent

if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

load_dotenv(CURRENT_DIR / ".env")

import streamlit as st

from app import llm, runner
from app.imaging import prepare_image


# ---------------------------------------------------------
# Streamlit configuration
# ---------------------------------------------------------

st.set_page_config(
    page_title="CodeDoodle",
    layout="wide"
)

# Load Groq settings from Streamlit secrets if available
for _name in (
    "GROQ_API_KEY",
    "GROQ_MODEL",
    "ENABLE_RUN",
    "DEMO_MODE"
):
    try:
        if _name in st.secrets:
            os.environ.setdefault(
                _name,
                str(st.secrets[_name])
            )
    except Exception:
        pass


# ---------------------------------------------------------
# Styling
# ---------------------------------------------------------

st.markdown(
    """
    <style>
    .stApp {
        background-image:
            linear-gradient(#cddae5 1px, transparent 1px),
            linear-gradient(90deg, #cddae5 1px, transparent 1px);
        background-size: 28px 28px;
    }

    h1 {
        letter-spacing: -0.02em;
        font-weight: 800;
    }

    button[kind="primary"],
    [data-testid="stBaseButton-primary"] {
        background: #ffd83a;
        color: #14283d;
        font-weight: 800;
        border: 2px solid #14283d;
        border-radius: 4px;
        box-shadow: 4px 4px 0 #14283d;
    }

    button[kind="primary"]:hover,
    [data-testid="stBaseButton-primary"]:hover {
        background: #ffe56b;
        color: #14283d;
        border-color: #14283d;
    }

    button[kind="primary"]:disabled,
    [data-testid="stBaseButton-primary"]:disabled {
        background: #e6e9ec;
        color: #56606c;
        border-color: #aab3bd;
        box-shadow: 4px 4px 0 #aab3bd;
    }
    </style>
    """,
    unsafe_allow_html=True
)


# ---------------------------------------------------------
# Session state
# ---------------------------------------------------------

ss = st.session_state

ss.setdefault("result", None)
ss.setdefault("code", "")
ss.setdefault("stdin", "")
ss.setdefault("run", None)
ss.setdefault("step", 0)


def go_to_step(delta: int) -> None:
    if not ss.result or not ss.result.get("trace"):
        return

    last = len(ss.result["trace"]) - 1

    ss.step = max(
        0,
        min(last, ss.step + delta)
    )


# ---------------------------------------------------------
# Header
# ---------------------------------------------------------

st.title("CodeDoodle")

st.write(
    "Photograph a flowchart, tree or state diagram. "
    "Get code you can run, and a trace of how it executes."
)


# ---------------------------------------------------------
# Groq API configuration check
# ---------------------------------------------------------

has_key = bool(os.getenv("GROQ_API_KEY"))

if os.getenv("DEMO_MODE") == "1":

    st.info(
        "Demo mode is enabled. Every sketch returns the same example."
    )

elif not has_key:

    st.warning(
        "No GROQ_API_KEY found. "
        "Add your Groq API key to the .env file and restart the app."
    )


# ---------------------------------------------------------
# Main layout
# ---------------------------------------------------------

left, right = st.columns(
    [5, 7],
    gap="large"
)


# =========================================================
# LEFT COLUMN - IMAGE UPLOAD AND ANALYSIS
# =========================================================

with left:

    st.subheader("Your sketch")

    use_camera = st.toggle(
        "Use the camera instead of a file"
    )

    if use_camera:

        image_file = st.camera_input(
            "Take a photo of your diagram",
            label_visibility="collapsed"
        )

    else:

        image_file = st.file_uploader(
            "Upload a photo of your diagram",
            type=["png", "jpg", "jpeg", "webp"]
        )

    if image_file is not None and not use_camera:

        st.image(image_file)

    # Programming language selection
    language_label = st.radio(
        "Write the code in",
        ["Python", "C++"],
        horizontal=True
    )

    language = (
        "python"
        if language_label == "Python"
        else "cpp"
    )

    # -----------------------------------------------------
    # Analyze uploaded diagram
    # -----------------------------------------------------

    if st.button(
        "Read my sketch",
        type="primary",
        disabled=image_file is None
    ):

        try:

            with st.spinner(
                "Reading your sketch. This usually takes 10 to 30 seconds..."
            ):

                jpeg, mime = prepare_image(
                    image_file.getvalue()
                )

                answer = llm.analyze_sketch(
                    jpeg,
                    mime,
                    language
                )

        except (ValueError, llm.LLMError) as err:

            st.error(str(err))

        except Exception as err:

            st.error(
                f"Unexpected error: {err}"
            )

        else:

            if (
                answer["diagram_type"] == "unrecognized"
                or not answer["code"].strip()
            ):

                st.warning(
                    "No programming diagram found in this photo. "
                    "Draw with a dark pen on plain paper, "
                    "fill the frame with the diagram, and avoid shadows."
                )

            else:

                ss.result = answer

                ss.code = answer["code"]

                ss.stdin = answer["sample_stdin"]

                ss.run = None

                ss.step = 0

    # -----------------------------------------------------
    # Display analysis result
    # -----------------------------------------------------

    result = ss.result

    if result:

        st.divider()

        st.subheader(
            result["title"]
        )

        st.write(
            f"{result['diagram_type'].replace('_', ' ').capitalize()}. "
            f"{result['summary']}"
        )

        if result["uncertainties"]:

            with st.expander(
                "Check these readings",
                expanded=True
            ):

                for doubt in result["uncertainties"]:

                    st.write(f"- {doubt}")


# =========================================================
# RIGHT COLUMN - GENERATED CODE AND EXECUTION
# =========================================================

with right:

    st.subheader("Code")

    if not ss.result:

        st.info(
            "Your code appears here after you read a sketch."
        )

    else:

        result = ss.result

        # -------------------------------------------------
        # View and edit tabs
        # -------------------------------------------------

        view_tab, edit_tab = st.tabs(
            ["View", "Edit"]
        )

        with view_tab:

            st.code(
                ss.code,
                language=(
                    "cpp"
                    if result["language"] == "cpp"
                    else "python"
                ),
                line_numbers=True
            )

        with edit_tab:

            st.text_area(
                "Edit the code",
                key="code",
                height=420,
                label_visibility="collapsed"
            )

        # -------------------------------------------------
        # Program input
        # -------------------------------------------------

        st.text_area(
            "Input (stdin)",
            key="stdin",
            height=80,
            help="Values your program reads, one per line."
        )

        # -------------------------------------------------
        # Run generated code
        # -------------------------------------------------

        if st.button(
            "Run",
            type="primary"
        ):

            if result["language"] == "python":

                with st.spinner("Running Python code..."):

                    start_time = time.time()

                    try:

                        # Executes locally; only run trusted code.
                        proc = subprocess.run(
                            [
                                sys.executable,
                                "-I",
                                "-c",
                                ss.code
                            ],
                            input=ss.stdin,
                            text=True,
                            capture_output=True,
                            timeout=5
                        )

                        duration = int(
                            (time.time() - start_time) * 1000
                        )

                        ss.run = {
                            "stdout": proc.stdout,
                            "stderr": proc.stderr,
                            "exit_code": proc.returncode,
                            "duration_ms": duration,
                            "timed_out": False,
                            "phase": "run"
                        }

                    except subprocess.TimeoutExpired:

                        ss.run = {
                            "stdout": "",
                            "stderr": "Execution timed out after 5 seconds.",
                            "exit_code": -1,
                            "duration_ms": 5000,
                            "timed_out": True,
                            "phase": "run"
                        }

                    except Exception as e:

                        ss.run = {
                            "stdout": "",
                            "stderr": str(e),
                            "exit_code": 1,
                            "duration_ms": 0,
                            "timed_out": False,
                            "phase": "run"
                        }

            else:

                st.info(
                    "Direct C++ compilation requires GCC or Clang "
                    "installed locally on Windows."
                )

        # -------------------------------------------------
        # Display execution output
        # -------------------------------------------------

        run = ss.run

        if run:

            ending = (
                "timed out"
                if run["timed_out"]
                else f"exit {run['exit_code']}"
            )

            st.caption(
                f"{ending} · {run['duration_ms']} ms"
            )

            if run["stdout"]:

                st.subheader("Output:")

                st.code(
                    run["stdout"],
                    language=None
                )

            if run["stderr"]:

                st.subheader("Errors / Trace:")

                st.code(
                    run["stderr"],
                    language=None
                )


# =========================================================
# EXECUTION TRACE
# =========================================================

result = ss.result

if result and result["trace"]:

    st.divider()

    st.subheader("How it runs")

    steps = result["trace"]

    step = min(
        ss.step,
        len(steps) - 1
    )

    back_col, next_col, count_col = st.columns(
        [1, 1, 6]
    )

    back_col.button(
        "Back",
        on_click=go_to_step,
        args=(-1,),
        disabled=step == 0
    )

    next_col.button(
        "Next",
        on_click=go_to_step,
        args=(1,),
        disabled=step == len(steps) - 1
    )

    count_col.caption(
        f"Step {step + 1} of {len(steps)}"
    )

    st.progress(
        (step + 1) / len(steps)
    )

    current = steps[step]

    with st.container(border=True):

        st.markdown(
            f"**{current['element'] or 'Step ' + str(current['step'])}**"
        )

        st.write(
            current["explanation"]
        )

        if current["state"]:

            st.code(
                current["state"],
                language=None
            )

    # -----------------------------------------------------
    # Display all execution steps
    # -----------------------------------------------------

    with st.expander("See all steps"):

        st.table(
            [
                {
                    "Step": s["step"],
                    "Diagram element": s["element"],
                    "What happens": s["explanation"],
                    "State": s["state"]
                }
                for s in steps
            ]
        )
