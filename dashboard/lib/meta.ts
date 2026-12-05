// One place for names, so a rename of the project touches only this file.
export const PROJECT = "VecContract";
export const PAPER_TITLE = "When Deleted Vectors Come Back";
export const PAPER_SUBTITLE = "Contract-aware stateful testing across vector database architectures";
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
