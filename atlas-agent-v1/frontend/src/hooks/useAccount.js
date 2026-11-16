import { createContext, useContext } from "react";

// The signed-in test account (mock sign-in: pages/LoginPage.js, backend/app/routes/auth.py), shared with every page:
// { id, name, email, role: "admin" | "member", organization, operator }. A member can't update the data.
export const AccountContext = createContext(null);
export default function useAccount() {
  return useContext(AccountContext);
}
export const isAdmin = account => account?.role === "admin";
