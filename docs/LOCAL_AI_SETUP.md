# Set up the AI notebook on Windows

This guide runs **the notebook source in this repository**. For a first look without typing commands, [open Home Edition or install the upstream Field Kit Lite preview](START_HERE.md). Home Edition opens in a browser without a model. The upstream Lite installer includes its own small model.

Three pieces work together on the same PC. **Field Tech Copilot** is the notebook you open in your browser. A **model** is a downloaded file that generates suggestions. A **model runner** is the program that loads that file and answers the notebook. Install **one** runner. Choose **Ollama** for the shortest setup, or **LM Studio** if you prefer to choose a model in a graphical interface.

## 1. Get the notebook ready

Do these steps once while connected to the internet.

1. Open the [Josh & Sons repository](https://github.com/JoshandSonsTechRepair/field-tech-copilot). Choose the green **Code → Download ZIP**. On Windows, right-click the ZIP, choose **Extract All**, and put the extracted project somewhere you plan to keep.
2. Open the folder that contains **pyproject.toml**, **README.md**, and the **src** folder. Click File Explorer’s address bar, type `powershell`, and press **Enter**. This opens a command window already in the right folder. Paste each command below and press **Enter** to run it.
3. Install **uv**, the tool that sets up Python for this project. If you already have it, skip the install. If Windows cannot find `winget`, use [uv's official Windows installation instructions](https://docs.astral.sh/uv/getting-started/installation/).

   ```powershell
   winget install --id=astral-sh.uv -e
   ```

4. Close PowerShell and reopen it **from the same project folder** so Windows can find the new command. Prepare the app, then load the bundled repair procedures. uv can download Python 3.12 for you.

   ```powershell
   uv sync --locked --python 3.12
   uv run fieldtech knowledge ingest .\knowledge\josh-and-sons-fieldtech-knowledge-v1
   ```

   **Success looks like** `Indexed 15 procedure card(s)` followed by the path to your notebook database. Keep the window open. Next, choose **A** or **B**.

## A. Ollama with Qwen3 8B

1. Install [Ollama for Windows](https://ollama.com/download/windows) and open **Ollama** from Start. It runs in the background. If you installed it with PowerShell already open, reopen PowerShell from the project folder.
2. Download the model once. The download for this version is about 5.2 GB. You also need enough free memory to run it. Wait until the command finishes, then confirm `qwen3:8b` appears in the list.

   ```powershell
   ollama pull qwen3:8b
   ollama list
   ```

3. Check the connection and start the notebook. The included profile supplies the model name and local address. Use the same profile for both commands.

   ```powershell
   uv run --env-file docs/profiles/ollama-qwen3-8b.env fieldtech doctor
   uv run --env-file docs/profiles/ollama-qwen3-8b.env fieldtech serve
   ```

   A successful check shows **PASS** for the model and the indexed cards. The second command opens your browser. Leave its PowerShell window open while you use the notebook. This profile gives the model up to five minutes to respond on a slower PC.

**To use it again**, open Ollama, open PowerShell from the same project folder, and repeat only the **serve** command. The model and your saved cases are already on the PC.

## B. LM Studio with a model you choose

1. Install [LM Studio](https://lmstudio.ai/download) and open **Discover**. Choose a **chat model** in GGUF format that fits the memory available on your computer. A smaller Qwen3 8B model is a reasonable starting point. A larger option is **Qwen3.6-35B-A3B, Q4_K_M**. Its model file is about 21 GB, and running it requires additional memory. [Download a model](https://lmstudio.ai/docs/app/basics/download-model) · [Qwen3.6-35B model listing](https://lmstudio.ai/models/qwen/qwen3.6-35b-a3b)
2. After the download finishes, open **Chat**, choose the downloaded model in the model selector and wait for it to load. Open **Developer**, set the server port to **1234**, keep **Serve on Local Network** off and select **Start server**. The notebook and runner communicate on this computer. [Local server instructions](https://lmstudio.ai/docs/developer/core/server)
3. Find the **model ID**. With LM Studio's default local settings, open `http://127.0.0.1:1234/v1/models` in your browser. Find your chosen chat model and copy the text between the quotes after `"id":`. The exact spelling matters. If you configured an API token, use the model identifier shown in LM Studio’s Developer view and keep authentication enabled.
4. In PowerShell in your project folder, paste this block, then enter the model ID when asked. The provider name `llama_cpp` selects the notebook’s compatible connection to LM Studio. The address ends in **/v1**.

   ```powershell
   $env:FIELDTECH_MODEL_PROVIDER = "llama_cpp"
   $env:FIELDTECH_MODEL_BASE_URL = "http://127.0.0.1:1234/v1"
   $env:FIELDTECH_MODEL_NAME = Read-Host "Paste the model ID, then press Enter"
   ```

   For a large model on a laptop, also run the line below. It gives the model up to ten minutes to answer. A faster response appears as soon as it is ready.

   ```powershell
   $env:FIELDTECH_MODEL_TIMEOUT_SECONDS = "600"
   ```

   Only if your LM Studio server **requires authentication**, set its private token for this PowerShell session as well. The prompt hides the characters you type. Keep the token out of your notebook and GitHub. [LM Studio authentication](https://lmstudio.ai/docs/developer/core/authentication)

   ```powershell
   $env:FIELDTECH_MODEL_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "LM Studio API token" -AsSecureString)).Password
   ```

5. Check the connection and open the app from that same window.

   ```powershell
   uv run fieldtech doctor
   uv run fieldtech serve
   ```

**To use it again**, start the LM Studio server with your model loaded. Open PowerShell in the project folder and repeat steps 4–5. PowerShell session settings go away when its window closes.

## Check that it works

The notebook normally opens at `http://127.0.0.1:8765`. **Local AI ready** means the runner recognizes the selected model. To check that it can also produce an answer, start the [practice case](START_HERE.md#walk-through-a-first-case). Wait for a suggested check or a question, record one observation, then reopen the case from the sidebar. After a successful online setup you can repeat the practice with Wi-Fi off to check your offline workflow. Use **Ctrl+C** in the serving window when you are done.

**Practice example.** One browser tab was silent while other audio worked. The model suggested selecting **Unmute site**, then playing the video again. It also speculated about malware without evidence. The mute setting was something the user could verify. There was no basis in that case to start malware removal. If **Local sources** is empty, the app has no cited procedure to show for that answer.

| What you see | What to do |
| --- | --- |
| **uv is not recognized** or **ollama is not recognized** | Reopen PowerShell after installing the relevant program. Try `uv --version` or `ollama --version` before continuing. |
| **pyproject.toml** or the knowledge folder cannot be found | In File Explorer open the folder that contains both **pyproject.toml** and **knowledge**, then type `powershell` in its address bar. |
| **Demo reasoning only** | The app is running the mock demo. Stop the serving window with **Ctrl+C** and use the **serve** command from your chosen model section. |
| **Needs attention**, model unavailable or model name missing | Open the runner. For Ollama, look for `qwen3:8b` in `ollama list`. For LM Studio, compare the port, exact model ID and any required token. Run **doctor** with the same settings as **serve**. |
| **0 cards** | Stop the notebook and rerun the **knowledge ingest** command in step 1 from the same folder with the same data location. |
| A case is waiting for an assessment, or the app reports that the last assessment failed | Open the case and check **Work completed** for your latest note or test result. If it is there, leave it in place. Check that the model runner is open and choose **Reassess**. The notebook shows a new suggestion only after it checks the answer against the current case. If the runner keeps timing out, try a smaller model. |
| The app says it withheld a suggestion | Enter a more specific observation and choose **Reassess**. Only act on a check you understand and can perform safely. |
| **Address already in use** on port 8765 | A notebook may already be open. Check the existing browser tab. To keep that notebook running, add `--port 8770` to your **serve** command and use the address it prints. |
| My earlier cases seem to be gone | Check the **Data:** path printed on startup. The source app normally stores `data\fieldtech.db` under the folder you ran it from. Lite, Home Edition and custom installations have separate storage. |

## Developer shortcuts

To see the source UI with simulated responses, complete step 1, then run `uv run fieldtech serve --provider mock`. For the development dependencies and tests, run `uv sync --locked --extra dev` and `uv run pytest`. To import your own reviewed procedure cards, use `uv run fieldtech knowledge ingest <folder>` with your folder path.

The app reads `FIELDTECH_*` environment variables. To use a personal settings file, supply it explicitly with `uv run --env-file .env fieldtech serve`. See the [configuration example](../.env.example) and [model/runtime notes](MODEL_AND_RUNTIME.md).
