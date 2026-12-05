# Josh & Sons Field Tech Knowledge — Starter Pack v1

Fifteen conservative procedure cards for Field Tech Copilot. The cards prioritize observation, reversible tests, data protection, and clear stop conditions. They are grounded in Microsoft and Dell primary documentation and were packaged on 2026-09-01.

This is decision support, not an autonomous repair manual. Confirm the exact device, preserve customer data, and use manufacturer service documentation before opening hardware or making destructive changes.

## Add the cards to the notebook

Open PowerShell in the project folder that contains `pyproject.toml` and run the following command. Use the same notebook data settings that you use to start the app.

```powershell
uv run fieldtech knowledge ingest .\knowledge\josh-and-sons-fieldtech-knowledge-v1
```

The command reports how many cards it indexed. See the [Windows notebook setup guide](../../docs/LOCAL_AI_SETUP.md) for the complete setup.

## Included subjects

- Windows connectivity and DNS scoping
- Controlled DNS client repair
- Non-destructive storage health triage
- External USB/SATA drive isolation
- Unstable-drive stop conditions
- Authorized BitLocker recovery
- Printer connection, queue, and application scoping
- Windows startup and recovery triage
- Dell no-power / no-POST / no-boot / no-video classification
- Blank screen and external display isolation
- Windows battery health reporting
- Thermal and fan symptom scoping
- Microsoft Defender malware triage
- Data copy and transfer verification
- DISM and SFC system-file repair

## Maintenance

Review the cards by 2027-03-01 or sooner if Microsoft or Dell changes the linked procedures. Do not add customer names, passwords, recovery keys, license keys, or private files to the knowledge folder.
