# Field Tech Copilot

Build a PC, figure out why it will not start, or keep track of a repair. **If this is your first build or your first time using AI, start with [Home Edition](downloads/Field-Tech-Copilot-Home-Edition.zip?raw=true).** It opens in a browser and works offline. You can use a laptop next to the computer you are fixing.

| What would you like to do? | Start here | What you need |
| --- | --- | --- |
| Build, troubleshoot or practice at home | [Home Edition walkthrough](docs/START_HERE.md#open-home-edition) | A browser and the small ZIP above. No model or account is needed to run the extracted guide. |
| Describe a repair in your own words and try a local AI | [Install the Windows Field Kit Lite preview](docs/START_HERE.md#try-the-ai-notebook-on-windows) | A supported Windows x64 PC. The original project's installer includes a small model. |
| Run **this repository's** AI notebook with a model of your choice | [Set up a local model, step by step](docs/LOCAL_AI_SETUP.md) | A Windows PC, an initial internet connection and either Ollama or LM Studio. |

**What is a model?** It is the part of the software that generates a suggested answer from your description. A *local* model runs on your own computer. Home Edition uses built-in guides. Field Kit Lite brings its own model. Only the third option asks you to choose and download one yourself.

**To share Home Edition**, download the ZIP, extract it, and give the person **Field-Tech-Copilot-Home.html**. They can open that one file in a browser and use the guide offline without a GitHub account. If they also want the optional Windows hardware check, share the full ZIP. If email refuses the attachment, use a download link the recipient can access or copy it to a USB drive.

## What you can do

**Home Edition**

- **Build a PC** follows 13 stages from matching parts to starting Windows. Select the graphics, cooler, drive and memory you know about. Each stage tells you what to look for before you mark it complete.
- **Troubleshoot** accepts everyday phrases such as “the fans spin but the screen is black.” Its 15 guides ask about what you can see. **Reference** includes an interactive motherboard map, a glossary and manufacturer sources.
- **Practice** lets you try six simulated builds and repairs. Start with **Build an AM5 office PC**, a ten-decision lab. Try the Intel gaming build next to see how the choice of processor changes where the monitor plugs in.
- **Test my finished PC** gives you 14 hands-on checks. Record passes, problems, skipped checks and observations. **My notebook** exports a restorable backup or a readable report.

**AI case notebook**

- Start a case in your own words. The notebook saves the symptoms, observations and completed tests, and can suggest one next check, ask a question or recommend stopping.
- In this repository's notebook, choose **Look only** when you want to inspect something before making changes. It gives you a built-in question about what you can see. You decide when to allow AI suggestions in that case.
- Record what actually happened, reassess and reopen the case later. See which local procedures an answer cites and export a Markdown handoff.
- The notebook checks for repeated tests and asks for confirmation on steps that could put data at risk. You carry out each physical or software check yourself.
- The source notebook includes 15 reviewed procedure cards covering Windows startup, display, power, networking, printers, storage and data preservation. You can import additional Markdown cards. The AI and the Home Edition guide have separate notebooks.

If a model guesses at a cause, treat it as a possibility until a check supports it. You can record that you are unsure or stop a case at any point.

## Try it in five minutes

1. Download the [Home Edition ZIP](downloads/Field-Tech-Copilot-Home-Edition.zip?raw=true). On Windows, right-click it, choose **Extract All**, then open **Field-Tech-Copilot-Home.html**.
2. Choose **Practice → Build an AM5 office PC → Start lab**. Answer the first question. Each choice explains what matters before you move on.
3. When you are ready to work on a real PC, choose **Build a PC** or **Troubleshoot**. Save a copy under **My notebook → Export backup** before moving to another browser or computer.

![First AM5 practice question with the parts list and three choices for memory and display connections.](docs/images/first-practice-lab.png)

For a worked AI example, where your work is saved, and help if a download or model will not start, use the [first-time guide](docs/START_HERE.md).

## Project and technical information

This repository contains the notebook source and a downloadable Home Edition. The linked Field Kit Lite installer is a preview published by the original **ben4mn/field-tech-copilot** project. Its bundled 1.7B model is intended for evaluating the workflow. The local-model guide explains how to connect the source notebook to a compatible model on your own hardware.

- [Setup, model options and troubleshooting](docs/LOCAL_AI_SETUP.md) · [Windows packaging and checksums](docs/WINDOWS_DISTRIBUTION.md)
- [Architecture](docs/ARCHITECTURE.md) · [Model and runtime](docs/MODEL_AND_RUNTIME.md) · [Evaluation](docs/EVALUATION.md)
- [Knowledge and safety](docs/KNOWLEDGE_AND_SAFETY.md) · [Security](SECURITY.md) · [Product brief](docs/PRODUCT_BRIEF.md) · [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Application source](src/fieldtech/) · [Procedure cards](knowledge/josh-and-sons-fieldtech-knowledge-v1/) · [Examples](examples/) · [Tests](tests/)

Keep customer notes, passwords, recovery keys, private manuals and notebook databases out of GitHub. Original project code is source-available under the [repository license](LICENSE). Bundled components retain their own terms in the [third-party notices](THIRD_PARTY_NOTICES.md).
