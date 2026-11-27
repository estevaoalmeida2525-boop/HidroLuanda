import { createIcons, icons } from "lucide";

export function renderIcons() {
    createIcons({
        icons,
        attrs: {
            "stroke-width": 1.8
        }
    });
}
