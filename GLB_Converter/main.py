import tkinter as tk
from tkinter import filedialog, messagebox
import os
# Dönüşüm mantığını içe aktarıyoruz
from converter_logic import convert_glb_to_tileset

class GLBTilesetConverterApp:
    def __init__(self, master):
        self.master = master
        master.title("GLB to HLOD 3D Tileset Converter (Pure Code)")
        master.geometry("450x150")

        # 1. Ana Çerçeve
        main_frame = tk.Frame(master, padx=10, pady=10)
        main_frame.pack(fill='both', expand=True)

        # 2. Durum Mesajı Etiketi
        self.status_label = tk.Label(main_frame, text="Lütfen bir GLB dosyası seçin.", wraplength=400)
        self.status_label.pack(pady=5)

        # 3. Buton
        self.convert_button = tk.Button(main_frame, text="GLB Dosyası Seç ve HLOD Tileset'e Dönüştür", 
                                        command=self.select_glb_file, height=2)
        self.convert_button.pack(pady=15, fill='x')

    def select_glb_file(self):
        """Kullanıcının dosya gezgininden GLB dosyası seçmesini sağlar."""
        
        # Dosya Gezginini (File Explorer) aç
        filepath = filedialog.askopenfilename(
            defaultextension=".glb",
            filetypes=[("GLB Files", "*.glb")]
        )
        
        if filepath:
            # Durum mesajını güncelle
            self.status_label.config(text=f"Seçilen dosya: {os.path.basename(filepath)}\nDönüşüm işlemi başlatılıyor. Lütfen bekleyin...")
            self.master.update()  # GUI'nin hemen güncellenmesini zorlar
            self.convert_to_tileset(filepath)

    def convert_to_tileset(self, glb_filepath):
        """Asıl dönüşüm mantığını çalıştırır."""
        
        output_dir = os.path.join(os.path.dirname(glb_filepath), "tileset_output")
        os.makedirs(output_dir, exist_ok=True) # Çıktı klasörünü oluştur

        try:
            # converter_logic.py'daki ana fonksiyonu çağır
            convert_glb_to_tileset(glb_filepath, output_dir, self.update_status)
            
            # Başarılı sonuç
            self.status_label.config(text=f"Başarılı! Tileset oluşturuldu ve '{output_dir}' klasörüne kaydedildi.")
            messagebox.showinfo("Başarı", f"GLB dosyası başarılı bir şekilde HLOD 3D Tileset'e dönüştürüldü ve '{output_dir}' klasörüne kaydedildi.")
            
        except Exception as e:
            # Hata oluştu
            error_message = f"Dönüşüm hatası: {e}"
            self.status_label.config(text=error_message)
            messagebox.showerror("Hata", error_message)

    def update_status(self, message):
        """Dönüşüm sırasında durumu güncellemek için bir geri çağrı (callback) fonksiyonu."""
        self.status_label.config(text=message)
        self.master.update()
        
if __name__ == "__main__":
    root = tk.Tk()
    app = GLBTilesetConverterApp(root)
    root.mainloop()