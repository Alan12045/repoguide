# Set up your free API key

RepoGuide reads code and writes answers using Google's Gemini AI. To use it, you need your own free Gemini API key - think of it as a personal password that lets RepoGuide use Gemini on your behalf. Getting one takes about 2 minutes, needs only a Google account, and no credit card.

Your key stays on your own computer. RepoGuide never sends it anywhere except directly to Google when it asks Gemini a question.

No Google account or no key? You can skip all of this and run RepoGuide fully offline with Ollama instead - see [Run fully offline with Ollama](../README.md#run-fully-offline-with-ollama) in the README.

## The easy way - the setup wizard

From the RepoGuide folder, run:

    python setup.py

It asks one question - **Gemini key** or **fully offline Ollama** - then does the rest: installs the backend packages, writes your `backend/.env`, and checks your choice actually works (it tests the key with Google, or checks Ollama is running and the model is downloaded, offering to download it for you). When it says "Setup done", you are ready to start the backend.

The steps below are the same thing by hand - useful if you prefer to see exactly what happens, or if the wizard cannot reach something.

## Part 1 - Get your free key

1. Open https://aistudio.google.com/apikey in your browser.
2. Sign in with any Google account (Gmail, Workspace, anything). If this is your first visit, accept the Terms of Service - Google then creates a project and a key for you automatically.
3. On the API keys page, click **Create API key** if you do not see a key listed yet, or simply copy the one that is already there.
4. Copy the key and keep it somewhere safe for a moment (you will paste it in Part 2).

That is the whole key hunt. The free tier covers normal personal use; if you ever hit its limit, answers pause until the limit resets, and the same page shows your usage.

## Part 2 - Give the key to RepoGuide

1. Open the `backend` folder where you put RepoGuide.
2. Make your settings file: copy the file named `.env.example` and rename the copy to `.env` (yes, just dot-env). On Windows you can do this in Notepad with "Save as" - on Mac, in Finder with duplicate + rename.
3. Open `.env` in any text editor and set these two lines:

       REPOGUIDE_LLM_PROVIDER=gemini
       REPOGUIDE_GEMINI_API_KEY=paste-your-key-here

   Replace `paste-your-key-here` with the key you copied. No quotes, no spaces around the `=`.
4. Save the file, then restart the backend: in its terminal press `Ctrl+C`, then run the start command again (`uvicorn app.main:app --port 8000`).

## Part 3 - Check it works

Open any repository on GitHub, click the **RepoGuide** button, and ask a question, like "what does this project do?". A real answer with citations means you are done.

If instead you see a "provider not configured" (503) message: the backend did not pick up the key. Check that the file is named exactly `.env`, that it sits in the `backend` folder next to `.env.example`, that the two lines have no typos or extra spaces, and that you restarted the backend after editing.

## Keep your key safe

- Never paste the key into a GitHub issue, chat, email, or screenshot. Anyone holding it can spend your free quota.
- The `.env` file is already on RepoGuide's ignore list, so `git` will not upload it by accident.
- If the key ever leaks: go back to https://aistudio.google.com/apikey, delete that key, make a new one, and update your `.env`.

## Prefer no key at all?

Install Ollama, run one command to download a local AI model, flip one line in `.env`, and RepoGuide works fully offline - no key, no internet, nothing leaves your PC. The steps are in the README: [Run fully offline with Ollama](../README.md#run-fully-offline-with-ollama).
