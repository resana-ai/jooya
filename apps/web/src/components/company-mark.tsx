import { Avatar } from "@resana/ui/avatar";
import { IconTile } from "@resana/ui/icon-tile";
import { Building2 } from "lucide-react";

/** The first letters of an employer, or a building when the posting names none. The name itself stands next to it. */
export function CompanyMark({ name }: { name?: string | null }) {
  return name ? <Avatar name={name} aria-hidden className="rounded-lg" /> : <IconTile soft><Building2 aria-hidden /></IconTile>;
}
