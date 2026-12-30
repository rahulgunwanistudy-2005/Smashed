/** "+14155550142" in the pieces a driver could read: 415, 555, 0142. */
export function phoneParts(number: string): string[] {
  const us = number.match(/^\+1(\d{3})(\d{3})(\d{4})$/);
  return us ? [us[1]!, us[2]!, us[3]!] : [number];
}

export function prettyNumber(number: string): string {
  const parts = phoneParts(number);
  return parts.length === 3 ? `(${parts[0]}) ${parts[1]}-${parts[2]}` : number;
}

export function spokenNumber(number: string): string {
  return phoneParts(number)
    .map((part) => part.split("").join(" "))
    .join(", ");
}
