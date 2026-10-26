import * as React from "react";
import { cva } from "class-variance-authority";
import { cn } from "../../lib/utils";

// shadcn/ui Badge (JS port), with Atlas's states: fresh (green), unchanged (neutral), overdue (gold), failed (red)
const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary text-primary-foreground",
        secondary: "border-border bg-secondary text-muted-foreground",
        outline: "border-border text-foreground",
        success: "border-success/30 bg-success/15 text-success",
        warning: "border-primary/30 bg-primary/15 text-primary",
        destructive: "border-destructive/30 bg-destructive/15 text-destructive",
        accent: "border-accent/30 bg-accent/15 text-[#7fd3de]"
      }
    },
    defaultVariants: { variant: "default" }
  }
);

function Badge({ className, variant, ...props }) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
