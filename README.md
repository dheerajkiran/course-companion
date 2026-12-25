# Course Companion

A desktop app for studying from lecture transcripts. Ask a question, read an answer,
and open the passages it came from. Conversations are saved so you can pick up where
you left off.

Answers run on your computer using Qwen2.5. MiniLM handles transcript search, and
SQLite stores the library and chat history. After the initial setup, the app works
offline without an API key or hosting account.

## Getting started

The setup script is for an Apple Silicon Mac and requires
[uv](https://docs.astral.sh/uv/). It creates a Python 3.12 environment, installs the
dependencies, downloads the models, and indexes the transcripts.

```sh
git clone https://github.com/dheerajkiran/course-companion.git
cd course-companion
bash scripts/setup_macos.sh
```

Before running setup, put your transcript `.txt` files in a folder named `transcripts`
beside the project folder. Filenames should start with a lecture number, such as
`001 - Introduction.txt`. Files ending in `.en_US.txt` also work.

Setup needs an internet connection and downloads about 1.15 GB of model files. Once
it finishes, open **Course Companion.app**. Keep the app inside the project folder
so it can find the Python environment and models. You can also double-click
**Launch Course Companion.command** or run:

```sh
./"Launch Course Companion.command"
```

On macOS, the launcher blocks network access through `sandbox-exec` when it is
available. Starting Python directly uses the same local models, but does not apply
that system-level restriction.

## Using the app

- Ask across the whole library or narrow the search to one section or lecture.
- Open a source reference to read the original transcript at that paragraph.
- Browse lectures by title or number and request a short summary.
- Reopen saved conversations, ask follow-up questions, or stop a response.
- Export a conversation with its source passages as a Markdown file.
- Check response times, errors, and source counts in Activity.

Some questions to try with the course library:

- Why does Terraform need state?
- How does the digital twin remember a conversation?
- How are embeddings used in the research pipeline?

## How search and answers work

Transcripts are split into overlapping passages while keeping their lecture titles
and paragraph numbers. The all-MiniLM-L6-v2 model turns each passage into a
384-dimension embedding. Search combines vector similarity with SQLite full-text
matches and title matches, then avoids returning too many similar passages.

Qwen2.5-1.5B-Instruct runs through llama.cpp in the Python process. It receives the
selected passages and a short conversation history, then streams its answer into
the desktop window. Both models load when needed and stay loaded for later questions.

An index refresh runs in a transaction. If it fails, the previous index stays usable.
Document IDs are kept across refreshes, and each answer saves a copy of its retrieved
passages alongside the conversation.

## Files and storage

| Path | Contents |
|---|---|
| `course_companion/` | Application code |
| `data/companion.sqlite3` | Search index, embeddings, conversations, and request history |
| `models/` | Downloaded models, model cards, licenses, and download fingerprints |
| `scripts/` | Setup, model download, network restriction, and desktop checks |
| `tests/` | Storage, retrieval, cancellation, and model tests |
| `artifacts/` | Screenshots and results produced by the desktop check |

Model files, conversations, the Python environment, and raw transcripts are kept
out of Git. The app reads transcript files without changing them. The original course
library contains 117 transcripts; lectures 3, 8, 32, 63, 88, 123, and 124 were not
provided.

## Running from the terminal

Run these commands from the project folder after setup:

```sh
.venv/bin/python -m course_companion --index
.venv/bin/python -m course_companion --search "How does conversation memory work?"
.venv/bin/python -m course_companion --ask "Why does Terraform need state?"
.venv/bin/python -m course_companion --search "prompt injection" --section 4
.venv/bin/python -m course_companion --rebuild
```

## Tests

```sh
.venv/bin/python -m pytest -m 'not integration' -q
sandbox-exec -f scripts/offline.sb .venv/bin/python -m pytest -m integration -q
sandbox-exec -f scripts/offline.sb .venv/bin/python scripts/check_desktop.py
.venv/bin/ruff check course_companion scripts tests
```

The integration tests need the downloaded models and an indexed transcript library.
The desktop check uses a temporary copy of the database and saves screenshots under
`artifacts/`. The commands above run model and desktop checks with network access
blocked. They still need access to the Mac's GPU.

## Current limits

- A model can give an incorrect answer even when its sources are relevant. Read the
  passages when checking an explanation. Invalid citation numbers are removed; if
  the model leaves references out, the app lists the retrieved passages separately.
- Weak search matches are declined, but the similarity threshold can still let an
  unrelated question through. It is not a factual accuracy check.
- Summaries cover selected passages rather than every paragraph. Transcript errors
  and outdated course information can also carry into an answer.
- Conversation history helps interpret follow-up questions. The app cannot run
  tools, modify files on its own, or look up current documentation. Quizzes are not
  implemented yet.

## Course concepts used

This is the practical project for five skill-training reports. It applies their
interface, storage, setup, retrieval, and testing concepts on a local machine.

| Report | Application here |
|---|---|
| 1. Building an AI application | Desktop interface, streaming, and input validation |
| 2. Deployment and persistence | Local packaging and saved conversations |
| 3. Deployment automation | Repeatable setup and launch scripts |
| 4. Data pipelines and agents | Transcript ingestion, embeddings, retrieval, and conversation context |
| 5. Monitoring and security | Request history, automated tests, cancellation, and error recovery |

The course's cloud deployments are not part of this app. Training reports and course
transcripts are not included in the repository.

## Models and libraries

- [Qwen2.5-1.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)
- [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
- [llama-cpp-python](https://github.com/abetlen/llama-cpp-python)
- [Qt for Python](https://doc.qt.io/qtforpython-6/)
