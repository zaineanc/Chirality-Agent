import React from "react";
import { Bell } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "../ui/popover";
import { Badge } from "../ui/badge";
import WhatsNewLines from "./WhatsNewLines";
import { when } from "../../utils/updates";

// The top bar's bell: a dot when an update finished since the user last looked; opens the latest update's "what's new"
export default function UpdatesBell({ latest, unseen, onOpen }) {
  return (
    <Popover onOpenChange={open => open && onOpen()}>
      <PopoverTrigger asChild>
        <button type="button" aria-label={unseen ? "What's new (new update)" : "What's new"}
          className="relative flex h-9 w-9 cursor-pointer items-center justify-center rounded-md border-0 bg-transparent text-muted-foreground hover:bg-secondary hover:text-foreground focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
          <Bell size={18} aria-hidden="true" />
          {unseen && <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-primary ring-2 ring-background" />}
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-96 max-w-[calc(100vw-24px)]">
        <div className="mb-3 flex items-center justify-between gap-2">
          <span className="font-display text-base font-bold">What's new</span>
          {latest && (
            <Badge variant={latest.failed ? "destructive" : latest.changed ? "success" : "secondary"}>
              {latest.failed ? `${latest.failed} failed` : latest.changed ? `${latest.changed} updated` : "No changes"}
            </Badge>
          )}
        </div>
        {latest ? (
          <>
            <div className="mb-3 text-xs text-muted-foreground">Update finished {when(latest.finished_at)}</div>
            <WhatsNewLines lines={latest.lines} limit={6} />
            <a href="#/sources" className="mt-4 inline-block text-sm font-semibold text-accent no-underline hover:underline">
              Data sources and update history
            </a>
          </>
        ) : (
          <div className="text-sm text-muted-foreground">No update recorded yet. Run Update data on Home.</div>
        )}
      </PopoverContent>
    </Popover>
  );
}
