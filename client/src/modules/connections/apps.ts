/** The apps ROX can connect to. The first six run in the top row of the marquee, the rest in the second. */
export type App = { name: string; logo: string };

export const APPS: App[] = [
  { name: "Gmail", logo: "/apps/gmail.png" },
  { name: "Google Calendar", logo: "/apps/google-calendar.png" },
  { name: "Google Tasks", logo: "/apps/google-tasks.png" },
  { name: "Notion", logo: "/apps/notion.svg" },
  { name: "Slack", logo: "/apps/slack.svg" },
  { name: "Calendly", logo: "/apps/calendly.svg" },
  { name: "Apollo", logo: "/apps/apollo.png" },
  { name: "Clay", logo: "/apps/clay.png" },
  { name: "Ahrefs", logo: "/apps/ahrefs.svg" },
  { name: "BuzzSearch", logo: "/apps/buzzsearch.svg" },
  { name: "Exa", logo: "/apps/exa.svg" },
  { name: "Linear", logo: "/apps/linear.png" },
];
