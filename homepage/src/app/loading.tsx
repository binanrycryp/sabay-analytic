import { BootLoader } from "@/components/brand/boot-loader";

/**
 * Root loading state.
 *
 * The workspace powering on, not a second interface. `BootLoader` owns the
 * staged startup sequence; this file only maps the route segment to it.
 */

export default function Loading() {
  return <BootLoader />;
}
