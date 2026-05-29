import tkinter as tk
import sqlite3
from main import start_attendance, export_to_excel

def add_student():
    name = name_entry.get()
    class_name = class_entry.get()

    conn = sqlite3.connect("database.db")
    conn.execute("INSERT INTO students VALUES (?,?)", (name, class_name))
    conn.commit()
    conn.close()

    status_label.config(text="Student Added ✅")

def start_class():
    class_name = class_entry.get()
    start_attendance(class_name)

def view_attendance():
    conn = sqlite3.connect("database.db")
    data = conn.execute("SELECT * FROM attendance").fetchall()
    conn.close()

    output.delete("1.0", tk.END)
    for row in data:
        output.insert(tk.END, str(row) + "\n")

# GUI
root = tk.Tk()
root.title("Face Attendance System")
root.geometry("500x500")

tk.Label(root, text="Name").pack()
name_entry = tk.Entry(root)
name_entry.pack()

tk.Label(root, text="Class").pack()
class_entry = tk.Entry(root)
class_entry.pack()

tk.Button(root, text="Add Student", command=add_student).pack(pady=5)
tk.Button(root, text="Start Attendance", command=start_class).pack(pady=5)
tk.Button(root, text="View Attendance", command=view_attendance).pack(pady=5)
tk.Button(root, text="Export to Excel", command=export_to_excel).pack(pady=5)

output = tk.Text(root, height=15)
output.pack()

status_label = tk.Label(root, text="")
status_label.pack()

root.mainloop()