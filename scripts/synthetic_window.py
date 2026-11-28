"""Human-launched P-stage test pattern. Contains no user application data."""

import tkinter as tk


def main() -> None:
    root = tk.Tk()
    root.title("Secure OBS MCP Synthetic Target")
    root.geometry("960x540")
    canvas = tk.Canvas(root, width=960, height=540, background="#112239", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    canvas.create_text(40, 40, anchor="nw", text="SECURE OBS MCP / SYNTHETIC TARGET",
                       fill="#ffffff", font=("Arial", 26, "bold"))
    canvas.create_text(40, 100, anchor="nw", text="Local acceptance pattern — no user content",
                       fill="#a6d5ff", font=("Arial", 17))
    for index, color in enumerate(("#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#b185db")):
        canvas.create_rectangle(40 + index * 175, 170, 200 + index * 175, 330, fill=color, outline="")
    box = canvas.create_rectangle(40, 400, 100, 460, fill="#ffffff", outline="")
    counter = canvas.create_text(40, 490, anchor="nw", fill="#ffffff", font=("Arial", 16))
    frame = 0

    def animate():
        nonlocal frame
        x = 40 + (frame * 8) % 820
        canvas.coords(box, x, 400, x + 60, 460)
        canvas.itemconfigure(counter, text=f"Synthetic frame: {frame:06d}")
        frame += 1
        root.after(50, animate)

    animate()
    root.mainloop()


if __name__ == "__main__":
    main()
