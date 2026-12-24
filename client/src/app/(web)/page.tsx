/** The website. Not designed yet, so it opens the agent's home. */
import { redirect } from "next/navigation";

export default function WebPage() {
  redirect("/home");
}
