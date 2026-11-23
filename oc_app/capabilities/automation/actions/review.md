# Walk the person through what waits for them

1. Read the open messages with `automation/inbox/list-messages`. If there are none, tell the person, and stop.
2. Give an overview first: how many, and which few matter most.
3. Take them one at a time. Read the whole message with `automation/inbox/get-message`, then open what it points
   to (the Task, the page, the draft) in its own module and see what actually happened. The message's summary
   alone is never the basis for what you tell the person.
4. Tell the person in a sentence or two what happened and what decision is theirs. Then wait for their answer.
5. Record what they said: `automation/inbox/mark-message-read` when they have seen it,
   `automation/inbox/acknowledge-message` when it asks for acknowledgement, `automation/inbox/snooze-message`
   when they want it later.
6. The matter behind a message (a Task's open question, say) is settled in its own module. Marking the message
   does not settle it: either do it there with the person now, or keep it for the closing list.
7. Tell the person how many messages were handled, how many remain, and which matters still need them.
