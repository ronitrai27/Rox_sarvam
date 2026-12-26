/** What the user can set for ROX, with the same limits as the gateway. */
export type Skill = { name: string; instructions: string; on: boolean };
export type Settings = { persona: string; skills: Skill[] };

export const LONGEST = 2000;
export const LONGEST_NAME = 60;
export const MOST_SKILLS = 10;
