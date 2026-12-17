import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"
import { clsx } from "clsx"
import { twMerge } from "tailwind-merge"
import type { ComponentProps } from "react"

const variants = cva("button", {
  variants: { variant: { default: "button-primary", outline: "button-outline", ghost: "button-ghost", destructive: "button-danger" } },
  defaultVariants: { variant: "default" },
})
// shadcn/ui Button composition with Radix Slot and class-variance-authority.
export function Button({ className, variant, asChild = false, ...props }: ComponentProps<"button"> & VariantProps<typeof variants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot : "button"
  return <Comp className={twMerge(clsx(variants({ variant }), className))} {...props} />
}
