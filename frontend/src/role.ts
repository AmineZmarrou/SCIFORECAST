import { createContext, useContext } from "react";

export const Admin = createContext(false);
export const useAdmin = () => useContext(Admin);
