# Demo guide

The demo shows the major use case of the 30% evaluation: UC-02 to UC-05 for one booking application.
It takes about 5 minutes. Practise it once before the evaluation.

## Before the demo
1. Start Docker Desktop and wait until it is ready.
2. Run the check. The last line must be `RESULT: ALL REQUIRED CHECKS PASSED`.
   ```powershell
   cd C:\fyp
   powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1
   ```
3. Choose the mode and start the application:

   | Mode | Command | Internet | What you see |
   |---|---|---|---|
   | **Fake** (safe, backup) | `powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1 -Fake` | not needed | Always the clinic example, always one failed test and one successful repair |
   | **Real** (Google Gemini) | set `LLM_MODE=real` in `.env`, then `powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1` | needed | Works for every booking request. Questions and repairs are different every time |

   Wait for the green text `Ready`, then open http://localhost:5173.
   The badge at the top of the page says `Fake LLM mode` in fake mode.

In fake mode only the answers of the language model are recorded. The scoring, the rules, the security scan, the
Docker sandbox and the tests are real.

## The demo, step by step (clinic example)

**1. Register and log in.** Click *Register*, type a name, an e-mail and a password (at least 8 characters).

**2. Create the project.** Click *New project*, type *Booking* and this request, then *Start project*:

> A small clinic wants patients to book appointments with a doctor; the receptionist can cancel or reschedule.

**3. Show the interpretations.** Open the tab *Interpretations*. Five independent readings of the same text are compared with
the reference list. In fake mode R6 has 20% and R7 has 40% confidence. Below 60% the system asks the client.
*Say:* "The system does not guess. Where the five readings do not agree, it asks."

**4. Answer the questions.** Open *Questions*. In fake mode there are two:
- R6 *Until when can an appointment be cancelled?* Choose "only until 24 hours before it starts".
- R7 *Who can see the appointments?* Choose "A patient can see only their own appointments."

Click *Send answers*. Only R6 and R7 are extracted again. Their confidence is now 80% and 100%.

**5. Edit and confirm.** Open *Requirements*. Click *Edit* at R1, change it to
"An appointment has a patient, a doctor, a date and a time." and click *Save*. Then *Confirm requirements*.
(In fake mode change only R1. The recorded tests belong to the other sentences.)

**6. Watch the pipeline.** The tab *Progress* shows every stage of Figure 5.15 and the messages between the agents.
In fake mode, look for these lines:
- "8 passed, 1 failed. Failure class ASSERTION."
- "Repair cycle 1: repair app/routers/appointments.py."
- "9 passed, 0 failed."

*Say:* "The first code allowed two appointments of one doctor at the same time. A test found it, and the Developer Agent
repaired only the router."

**7. Open the result.** The tab *Result* shows the tests of every requirement, the two test runs, the repair, the Bandit scans
and the code files. In *Code files* choose version 1 and then version 2 of `app/routers/appointments.py`:
the function `_check_free` is new.

## Other requests for real mode
Tested on 2026-12-27 with `gemini-3.1-flash-lite`. All reached BundleReady and every requirement was covered. Another run of the same
request can have other questions and repairs.

| Request | Questions | Repairs | Tests | Time |
|---|---|---|---|---|
| Clinic (text above) | 1 | 0 | 8 of 8 | 67 s |
| I have a hair salon. Customers book a time with a hairdresser for a service like haircut or coloring. A hairdresser cannot have two customers at the same time. The manager can change or delete bookings. | 2 | 1 | 8 of 8 | 81 s |
| Our university needs a system to reserve meeting rooms. Teachers reserve a room for a date with a start and end time and write the purpose. The admin approves or rejects reservations. | 0 | 2 | 9 of 9 | 86 s |

## If something goes wrong
| Problem | What to do |
|---|---|
| `Port 8000 is already in use` | Close the old server windows and start again. |
| `Docker is not running` | Start Docker Desktop, wait, start again. |
| The project is `Halted` and the text says that the language model is not available | No internet, or the limit of the free Gemini plan is reached. Close the windows and use `-Fake`. |
| No question or no repair in real mode | This can happen: the readings agree, or the first code is correct. Use `-Fake` to show both. |

To stop the application, close the two server windows.
