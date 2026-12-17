export const DANGER_TYPES = [
  {
    id: "equipment",
    label: "遊具の破損",
    short: "遊",
    color: "#d97706",
  },
  {
    id: "hornet",
    label: "スズメバチ",
    short: "蜂",
    color: "#dc2626",
  },
  {
    id: "suspicious",
    label: "不審者",
    short: "不",
    color: "#7c3aed",
  },
  {
    id: "other",
    label: "その他",
    short: "他",
    color: "#334155",
  },
] as const;

export type DangerType = (typeof DANGER_TYPES)[number]["id"];

export type Report = {
  id: string;
  lat: number;
  lng: number;
  type: DangerType;
  title: string;
  memo: string;
  createdAt: string;
  status?: "pending" | "published" | "rejected";
  authorId?: string;
  updatedAt?: string;
};

export type ReportNotice = {
  id: number;
  reportId: string;
  message: string;
  createdAt: string;
  readAt: string | null;
};

export type MapPoint = {
  lat: number;
  lng: number;
};

export const HACHIOJI = {
  lat: 35.6558,
  lng: 139.3239,
} as const;

export function dangerTypeById(id: DangerType) {
  const found = DANGER_TYPES.find((item) => item.id === id);
  if (!found) {
    return DANGER_TYPES[DANGER_TYPES.length - 1];
  }
  return found;
}
