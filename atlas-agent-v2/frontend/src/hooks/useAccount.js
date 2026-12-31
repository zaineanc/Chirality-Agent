import { createContext, useContext } from "react";

// The signed-in test account (mock sign-in: components/landing/SignInDialog.js, backend/app/routes/auth.py), shared with every page:
// { id, name, email, role: "admin" | "intermediary" | "reviewer" | "member", organization, operator }. Only the admin
// updates the data; the admin, intermediaries and reviewers review shared files (backend/sharing/roles.py).
export const AccountContext = createContext(null);
export default function useAccount() {
  return useContext(AccountContext);
}
export const isAdmin = account => account?.role === "admin";
export const reviews = account => ["admin", "intermediary", "reviewer"].includes(account?.role);
