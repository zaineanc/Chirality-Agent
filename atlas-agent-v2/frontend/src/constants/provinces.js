// The provinces' names by code ("All" for every province)
// The province as the backend takes it: "All" = every province (null), else its code
export function provinceOrNull(province) {
  if (province === "All") return null;
  return province;
}
export const PROVINCES = { All: "All", AB: "Alberta", SK: "Saskatchewan", BC: "British Columbia" };
