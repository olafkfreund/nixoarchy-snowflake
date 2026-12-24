# Security notes

## Sign-ins and the agent desktop

An agent working in its own desktop can ask you to sign in. Nixi shows a card: **Show me**, then **Done**, or **Not now**.

- You type secrets yourself, and Nixi does not see them. The check after **Done** reads that one window once, at most 2000 characters, and keeps none of it. The read skips password and other secret fields (PINs, one-time and verification codes); other visible text, including what was typed into an ordinary field such as an email address, can be in it.
- Your own show and hide need no grant and give the agent nothing. The agent's own show and hide need your `foreground` grant. Each sign-in asks once.
- The card shows the site's hostname for your eyes only.
- The pause during a sign-in and **Stop** cover only Nixi's brokered tools. "Nothing from the agent touches it" means nothing from those tools.
- At Mechanic, a shell can still run `omarchy agent` outside this flow.
- ai-mirror's screenshot and accessibility tools, and a Mechanic shell, can still see a window shown during a sign-in. A sign-in is not refused while ai-mirror controls the screen.
- When you ask, Nixi says "No agent is controlling your screen through Nixi's tools" when that is true. It does not say more.
