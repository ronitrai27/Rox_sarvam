/** The apps in the dialog. A slug is the name Composio uses; apps without one cannot be connected yet. The first six run in the top row of the marquee, the rest in the second. */
export type App = { name: string; logo: string; slug?: string };

export const APPS: App[] = [
  { name: "Gmail", logo: "/apps/gmail.png", slug: "gmail" },
  {
    name: "Google Calendar",
    logo: "/apps/google-calendar.png",
    slug: "googlecalendar",
  },
  { name: "Google Tasks", logo: "/apps/google-tasks.png", slug: "googletasks" },
  { name: "Notion", logo: "/apps/notion.svg", slug: "notion" },
  { name: "Slack", logo: "/apps/slack.svg", slug: "slack" },
  { name: "Calendly", logo: "/apps/calendly.svg", slug: "calendly" },
  { name: "Apollo", logo: "/apps/apollo.png" },
  { name: "Clay", logo: "/apps/clay.png" },
  { name: "Ahrefs", logo: "/apps/ahrefs.svg" },
  { name: "BuzzSearch", logo: "/apps/buzzsearch.svg" },
  { name: "Exa", logo: "/apps/exa.svg" },
  { name: "Linear", logo: "/apps/linear.png", slug: "linear" },
];
