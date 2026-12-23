import { api } from "./api.js";

/** Saves the name of a server in its Minekube address. An error when someone else has it. */
export const takeMinekubeName = (id, name) => api("POST", `/api/mc/servers/${id}/minekube`, { name });
