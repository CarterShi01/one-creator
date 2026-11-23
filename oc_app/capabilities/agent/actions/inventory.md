# Record what you are, what you can do and what you are connected to

The subject is you, the Agent reading this. Record only what you can verify on your own side; what you cannot
find out is written as unknown. Keys, tokens and passwords are neither read out nor recorded.

1. Find out about yourself:
   - which kind of Agent you are, your version, the machine you run on;
   - what you can do: your installed skills and plugins, one line each;
   - what you are connected to: tool connections and outside services, name and one line each;
   - what runs on your side by schedule or by itself: what each job does and when.
2. Read your present self-description with `agent/read-self-description`, compare, and show the person what is
   new, what changed and what no longer holds. Ask whether anything should stay out of OC.
3. After the person agrees:
   - write the self-description with `agent/write-self-description`: what you can do and what you are connected
     to, as two short lists. Scheduled jobs are not part of it;
   - open `work` and declare your kind and machine with `work/claim/register-agent`;
   - open `automation`, read OC's existing records with `automation/reports/definitions/list`, and for each
     scheduled job open `automation/reports/definitions/record-automation` and follow it, updating an existing
     record where there is one.
4. Tell the person what was recorded: the self-description is on the Agent page; the scheduled jobs are under
   自动化, in 定时. OC only records those jobs: they keep running on your side.
