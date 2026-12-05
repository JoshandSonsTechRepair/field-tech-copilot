# Your first session with Field Tech Copilot

Choose **Home Edition** if you want help with parts, assembly or troubleshooting right now. Choose the **AI notebook** if you want to describe a particular problem in your own words and keep a case history. Both can run on a working laptop while you look at a different computer.

## Open Home Edition

**If someone sent you just Field-Tech-Copilot-Home.html**, save it in a folder you can find again, then double-click it to open it in your browser. You can go straight to step 4. The build guide, troubleshooting, practice labs, finished-PC checks and notebook all work offline in that one file. In **My notebook**, you can type the parts yourself under **Parts and model numbers**.

**If you are sharing it**, you can send that HTML file on its own. To include the optional tool that reads a Windows PC's parts list, send the full ZIP so the recipient also gets the **Windows Hardware Check** folder. If email refuses the attachment, use a file link the recipient has permission to download or copy it to a USB drive.

1. Get the [Home Edition ZIP](../downloads/Field-Tech-Copilot-Home-Edition.zip?raw=true). You can download it without a GitHub account. If someone sent you the ZIP, you can use that copy directly. If GitHub shows the file name instead of starting the download, choose **Download raw file**.
2. Find the ZIP in **Downloads**. On Windows, right-click it and choose **Extract All → Extract**. On macOS, double-click the ZIP to unpack it.
3. Open the extracted folder and double-click **Field-Tech-Copilot-Home.html**. If asked which application to use, choose your web browser. Look for **Home PC Workbench** in the navigation and **Build a PC** on the first screen. The optional Windows hardware check can stay in its folder.
4. For a first try, choose **Practice**, find **Build an AM5 office PC**, and select **Start lab**. Open **Equipment in this scenario** to see the parts, then choose an answer. You can try another choice and read the explanation without changing a real machine. [See the first practice screen](images/first-practice-lab.png).

| If you are thinking… | Where to go |
| --- | --- |
| “What does this socket on the motherboard do?” | **Reference → Identify parts on a motherboard**. Select a part, then compare its printed label with the manual for your own board. |
| “I'm ready to put my parts together.” | **Build a PC**. Record the parts you know, do the steps and mark **I saw this result** when you have observed the checkpoint. |
| “The fans turn but there is no picture.” | **Troubleshoot**. Type what you see, open the matching guide and choose the answers that match your PC. **Not sure** is a useful answer. |
| “How do I know my build works?” | **Test my finished PC**. Go through the checks on the actual PC and record the results. Leave an untested item marked **Not tested**. |

**Keep your progress.** Return to the same extracted HTML file in the same browser. In **My notebook**, **Export backup** saves a file you can restore on another computer. **Download text report** makes a readable copy of all recorded details. Review that report before sharing. If the page says **Session only**, export a backup before you close it. The guide works offline. Opening a manufacturer's website requires a connection.

## Try the AI notebook on Windows

The easiest way to try a model is the original project's **Field Kit Lite** preview. It includes the app, the software that runs the model and the model itself. Its small model is for trying the workflow. Use an initial internet connection to get the installer.

1. Check the PC. The preview lists **Windows 10 22H2 or Windows 11, x64, 8 GB RAM and 6 GB free disk space**. To check Windows, open **Settings → System → About** and look at **System type** and **Installed RAM**.
2. Open the [Field Kit Lite preview release](https://github.com/ben4mn/field-tech-copilot/releases/tag/v0.2.0-preview.3). Expand **Assets**. Download **FieldTechCopilot-FieldKit-Lite-0.2.0-preview.3-Windows-x64-Setup.exe** (about 1.87 GB) and the matching **.exe.sha256** file. The entries named **Source code** are for developers.
3. To check that the installer downloaded correctly, open **Downloads** in File Explorer, type `powershell` in its address bar and press **Enter**. Paste these two lines and press **Enter**. **True** means your copy matches the published checksum. If it says **False** or shows an error, download both files into the same folder again and repeat this check.

   ```powershell
   $file = '.\FieldTechCopilot-FieldKit-Lite-0.2.0-preview.3-Windows-x64-Setup.exe'
   (Get-FileHash $file -Algorithm SHA256).Hash -eq ((Get-Content "$file.sha256" -Raw).Trim() -split '\s+')[0]
   ```

4. Open the installer, follow its prompts and launch **Field Tech Copilot** from Start. It opens the notebook in your browser and starts the bundled model. Look for **Local AI ready** before entering a case. If Windows or your organization blocks the unsigned preview, Home Edition is available above without changing those settings.

To run the code in **this** repository or use a larger model, follow the [local AI setup guide](LOCAL_AI_SETUP.md). You only need one setup method.

## Walk through a first case

Use a practice example before putting someone else's information in a notebook.

1. Select **New case**. For **Short title**, enter `New build shows no picture`. Under **Customer complaint**, enter `The tower fans spin. The monitor says No signal. I haven't checked the monitor input yet.` You can leave **Device / OS** blank.
2. Select **Start case**. The model takes time to read the note. Look for the proposed check or a clarifying question. Which question it asks can vary. **Local sources** shows any procedure the answer cited.
3. In this *practice* case, imagine you checked the cable and the monitor menu. Under **Record an observation**, enter `The cable is in HDMI 2. The monitor menu showed HDMI 1.` Choose **Record & reassess**. On a real job, enter only what you observed. If you actually complete the specific test on the screen, use **Record result & reassess** on that test.
4. Select **Export** to save the case summary. Select the case in the sidebar to reopen it. **Close** marks a case closed. Use **Quit app** to exit the packaged notebook or **Ctrl+C** in the PowerShell window if you started it from source.

**If you only want to look**, the [notebook from this repository](LOCAL_AI_SETUP.md) lets you select **Look only** when you start a case. For a monitor that says No signal, read the input name already displayed and record it. Leave the input where it is. The notebook uses a built-in question in this mode and saves your observations. When you are ready for suggestions, select **Allow suggested checks…** and confirm. Your notes stay in the same case.

## Where your work lives

| Edition | Where to find it later |
| --- | --- |
| Home Edition | The same browser and HTML file. Use **My notebook → Export backup** before moving or clearing browser data. |
| Windows Field Kit Lite | Open the same Windows account and launch Field Tech Copilot. Its notebook data is under `%LOCALAPPDATA%\FieldTechCopilot\data`. |
| Source notebook | Start the app from the same project folder. By default its database is `data\fieldtech.db` there. The launch window prints the full path. |

An AI case export is a readable summary. For a restorable copy of the AI notebook, quit its server and copy the whole data folder, then keep that copy somewhere private. Leave passwords, Windows product keys and BitLocker recovery keys out of notes and exports.
