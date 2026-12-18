# ForgeAI Demo Script

## Introduction

“ForgeAI helps us create AI assistants from a short description and company documents. I’ll build an HR assistant, try a question, then use an existing agent to show its saved test results.”

## Build an HR assistant

1. Open **2. Build an Agent**.
2. Paste the text from [assistant_brief.txt](../demo_runs/quick_build_test/assistant_brief.txt) into **Assistant Brief**.
3. In the documents folder field, enter `demo_runs\hr_policy_assistant\documents`.
4. Click **1. Inspect Documents & Start Intake Interview**. Answer any questions shown.
5. Click **2. Run Groundability Guard & Generate Agent**.

“ForgeAI reads the HR documents and creates an assistant that answers supported questions and refuses questions the documents do not cover.”

## Try the new assistant

Open **7. Generated Agent Chat** and select the new HR assistant.

Ask: **“How many days of paid annual leave do full-time shore staff get, and how many can they carry over?”**

Expected: **“Full-time shore staff get 22 working days of paid annual leave per year. Up to 5 unused days can carry over and must be used by March 31.”**

“The answer should also show a citation to the leave policy.”

## Show saved results

To save time, select **[Workspace] HRAssistant (hr_policy_assistant)** in the sidebar’s **Active Project / Agent** menu.

- Open **4. Evaluation** to show the saved scorecard and test cases.
- Open **5. Optimization** to show the saved score changes and improvement history.
- Open **6. Reports** to show the final report and downloads.
- Open **7. Generated Agent Chat** to ask the prepared HR questions and show citations or a refusal.

## Closing

“ForgeAI can build an assistant from HR documents, check its answers, improve it, and let staff chat with it. It cites its sources and does not guess when information is missing.”

## Before the demo

- Start the Streamlit app.
- Confirm `demo_runs\hr_policy_assistant\documents` is available.
- The new agent is for the short live build. Use the existing HRAssistant for saved evaluation and report results.
