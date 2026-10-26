import { Toaster as Sonner } from "sonner";

// shadcn/ui Sonner (JS port): the app's toasts, in Atlas's dark palette
function Toaster(props) {
  return (
    <Sonner
      theme="dark"
      position="bottom-right"
      toastOptions={{
        style: { background: "#1d2838", border: "1px solid #243041", color: "#e8edf3", fontFamily: '"IBM Plex Sans", sans-serif' }
      }}
      {...props}
    />
  );
}

export { Toaster };
