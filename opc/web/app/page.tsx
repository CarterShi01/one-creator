import { redirect } from "next/navigation";

/** 消息是默认落地页(ADR-0065:act-first)。 */
export default function Home() {
  redirect("/messages");
}
