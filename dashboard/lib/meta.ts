// One place for names, so a rename of the project touches only this file.
export const PROJECT = "Revenant";
export const PAPER_TITLE = "Revenant: Contract-Aware Stateful Testing of Vector Database Systems";
export const PAPER_SUBTITLE = "Contract-aware stateful testing of vector database systems";
export const AUTHORS = ["Gaurang Pant", "Shreya Singh", "Deepak"];
export const AFFILIATION = "School of Computer Science and Engineering, Galgotias University";

export const NAV = [
  { href: "/", num: "0", label: "Overview" },
  { href: "/method", num: "1", label: "Method & oracles" },
  { href: "/qdrant", num: "2", label: "Qdrant, 23 releases" },
  { href: "/engines", num: "3", label: "Four engines" },
  { href: "/benchmark", num: "4", label: "Seeded benchmark" },
  { href: "/reproduce", num: "5", label: "Run reproducers" },
] as const;
