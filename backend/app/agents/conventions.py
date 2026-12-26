"""Module M5 – API conventions of generated applications – owner: Muhammad Azeen Waqas – used by FR-DV-01 and FR-QA-01

The Developer Agent and the QA/Repair Agent work separately. Both prompts contain these rules, so
the tests check the behaviour that the code is asked to have.
"""

CONVENTIONS = """- POST /api/<table> creates a record and answers 201 with the record. POST actions and PUT answer 200 with the \
changed record. DELETE answers 204 without content.
- GET /api/<table> answers 200 with a JSON list of all visible records, ordered by id.
- A record in an answer contains id, created_at and every column. Dates and times are ISO text \
("2030-05-01", "10:00:00", "2030-05-01T10:00:00").
- PUT gets only the columns of its body in the design and changes only these columns.
- The user is sent in the headers X-User-Name and X-User-Role. No role: 401. A role that may not use the endpoint: 403. \
The function require_role of app/auth.py already does both.
- If users may only see or change their own records, a record is their own when the person column has the same text as \
X-User-Name. Lists contain only their own records; a record of somebody else answers 403.
- An id that does not exist: 404. A missing or wrong value in the body: 422.
- A business rule that forbids the change (for example the same time is already taken, or it is too late): 409.
- A cancelled record stays in the table with a changed status. It does not block a time any more.
- "Now" is dt.datetime.now() without a time zone."""
