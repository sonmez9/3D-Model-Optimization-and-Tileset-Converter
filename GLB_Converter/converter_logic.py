import struct
import json
import numpy as np
import os
import shutil
import trimesh 
import sys

# =================================================================
# YARDIMCI FONKSİYONLAR
# =================================================================

def numpy_encoder(obj):
    """
    JSON.dump() içinde NumPy tiplerini standart Python tiplerine dönüştürür.
    Bu fonksiyon, boundingBox'taki numpy.float32 hatasını çözer.
    """
    if isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")

def calculate_bounding_box(mesh):
    """Trimesh'ten OGC 3D Tiles Box formatını alır."""
    
    # Trimesh'in bound'larını kullan
    center = mesh.centroid
    bounds = mesh.bounds
    
    # Sınırlayıcı kutunun yarım boyutları
    half_size = (bounds[1] - bounds[0]) / 2.0
    
    # 3D Tiles Box formatı: [center_x, center_y, center_z, x_axis_half_length, 0, 0, 0, y_axis_half_length, 0, 0, 0, z_axis_half_length]
    box_volume = [
        center[0], center[1], center[2],
        half_size[0], 0, 0,
        0, half_size[1], 0,
        0, 0, half_size[2]
    ]
    return box_volume

# =================================================================
# BÖLÜM 1: MESH İŞLEME VE LOD ÜRETİMİ (TRIMESH İLE)
# =================================================================

def generate_lod_meshes(initial_mesh, lod_levels, update_status):
    """
    Trimesh kütüphanesini kullanarak 5 farklı Detay Seviyesi (LOD) oluşturur.
    """
    update_status("Adım 2/5: 5 Detay Seviyesi (LOD) Oluşturuluyor (TRIMESH QEM)...")
    
    lod_meshes = []
    
    # Hedef Üçgen Koruma Oranları: Kademeli geometrik azalmayı sağlar.
    target_ratios = [
        0.01,  # LOD 1: Orijinal üçgenlerin %1'i (En kaba hali)
        0.05,  # LOD 2: Orijinal üçgenlerin %5'i
        0.15,  # LOD 3: Orijinal üçgenlerin %15'i
        0.30,  # LOD 4: Orijinal üçgenlerin %30'u
        1.00   # LOD 5: Orijinal üçgenlerin %100'ü (Basitleştirilmeyecek)
    ] 
    
    num_faces = len(initial_mesh.faces)
    
    for i, ratio in enumerate(target_ratios):
        
        target_faces = int(num_faces * ratio)
        
        if ratio == 1.0:
            # LOD5 (veya 1.0 oranı) için basitleştirme yapma
            simplified_mesh = initial_mesh
        else:
            update_status(f"  > LOD {i+1} oluşturuluyor: Hedef {target_faces} üçgen (%{int(ratio*100)}).")
            
            # Trimesh'in Quadric Error Metric (QEM) algoritması kullanılır.
            try:
                simplified_mesh = initial_mesh.simplify_quadric_decimation(
                    face_count=target_faces 
                )
            except Exception as e:
                update_status(f"Hata: LOD {i+1} için basitleştirme başarısız oldu. (Hata: {e}) Orijinal mesh kullanılıyor.")
                simplified_mesh = initial_mesh
            
        lod_meshes.append(simplified_mesh)
        update_status(f"  > LOD {i+1} Oluşturuldu. Üçgen Sayısı: {len(lod_meshes[-1].faces)}")
        
    return lod_meshes


# =================================================================
# BÖLÜM 2: TILESET OLUŞTURUCU
# =================================================================

def create_hlod_tileset(glb_filenames, bounding_box, lod_levels, output_dir):
    """HLOD hiyerarşisini oluşturur ve tileset.json dosyasını yazar."""

    # GÜNCELLENMİŞ Geometric Error Değerleri:
    # LOD 5'e (en yüksek detaya) geçişi zorlamak/geciktirmek için bu değerler kullanılır.
    # Düşük değerler, Cesium'u daha yakından geçiş yapmaya zorlar (daha fazla zoom).
    target_errors = [
        100.0, # LOD 1 (index 0) - Çok uzaktan görünür
        30.0,  # LOD 2 (index 1)
        10.0,  # LOD 3 (index 2)
        2.0,   # LOD 4 (index 3) - KRİTİK: Düşük değer, LOD 5'e geçişi geciktirir (daha fazla yaklaşma gerektirir).
        0.0    # LOD 5 (index 4) - En son ve en detaylı LOD'un hatası 0'dır.
    ]

    # Özyinelemeli (Recursive) HLOD Ağacı Oluşturma
    def create_hlod_tree(lod_index):
        current_lod_filename = glb_filenames[lod_index]
        
        # geometric_error artık listeden alınır.
        geometric_error = target_errors[lod_index] 
        
        tile = {
            "boundingVolume": {"box": bounding_box},
            "geometricError": geometric_error,
            "content": {"uri": current_lod_filename}
        }
        
        # Son LOD değilse, bir sonraki seviyeye geçişi tanımla
        if lod_index < lod_levels - 1:
            tile["refine"] = "REPLACE" # Ebeveyn tile, çocuk tile ile yer değiştirilir.
            child_tile = create_hlod_tree(lod_index + 1)
            tile["children"] = [child_tile] 

        return tile

    # Tileset JSON'u Oluşturma
    root_tile = create_hlod_tree(0) # En düşük detay (LOD 1) ile başla

    tileset_json = {
        "asset": {
            "version": "1.1",
            "generator": "TrimeshBasedGLBConverter_HLOD"
        },
        "geometricError": target_errors[0] * 2, # Tüm ağacın başlangıç hatası
        "root": root_tile
    }

    # tileset.json dosyasını kaydetme
    tileset_output_path = os.path.join(output_dir, "tileset.json")
    with open(tileset_output_path, 'w') as f:
        # NumPy Encoder'ı kullanarak JSON yazma
        json.dump(tileset_json, f, indent=4, default=numpy_encoder) 
        
    return tileset_output_path

# =================================================================
# BÖLÜM 3: ANA KONTROL FONKSİYONU
# =================================================================

def convert_glb_to_tileset(glb_filepath, output_dir, update_status):
    """
    GLB'yi okur, LOD'ları oluşturur, GLB'leri yazar ve tileset.json'u oluşturur.
    """
    update_status("Adım 1/5: GLB Dosyası Trimesh ile Okunuyor (Sadece Geometri)...")
    
    # 1. Trimesh ile GLB'yi Oku (Basitleştirme için sadece geometriyi al)
    try:
        # force='mesh' ile sadece geometri verilerini yükle (doku/materyal yok).
        initial_mesh = trimesh.load(glb_filepath, force='mesh', process=False)
        
        if initial_mesh is None or not isinstance(initial_mesh, trimesh.Trimesh):
             # Eğer yüklenen şey bir Scene ise, içindeki ilk mesh'i almayı dene
             scene = trimesh.load(glb_filepath, force='scene', process=False)
             if scene.geometry:
                initial_mesh = list(scene.geometry.values())[0]
             else:
                raise ValueError("GLB dosyası geçerli 3D mesh geometri içermiyor.")

    except Exception as e:
        raise RuntimeError(f"Trimesh GLB Okuma Hatası: {e}")

    update_status(f"Adım 1/5 Tamamlandı. Başlangıç Verisi: {len(initial_mesh.vertices)} Köşe, {len(initial_mesh.faces)} Üçgen.")
    
    # 2. 5 LOD Mesh'i Oluştur
    lod_levels = 5
    # Basitleştirme algoritması LOD 1'den 5'e kadar tüm mesh'leri oluşturur.
    all_lod_meshes = generate_lod_meshes(initial_mesh, lod_levels, update_status)
    
    # LOD 5'i (orijinal mesh) dışarıda bırakıp, LOD 1-4'ü ihracat listesine alıyoruz.
    lod_meshes_to_export = all_lod_meshes[:-1] 
    
    # 3. Bounding Box Hesapla (Orijinal Mesh'ten)
    bounding_box = calculate_bounding_box(initial_mesh)
    update_status("Adım 4/5: Sınırlayıcı Hacim (Bounding Box) Hesaplandı.")
    
    # 4. Her LOD'u GLB olarak kaydet veya kopyala
    update_status("Adım 5/5: LOD Meshes'ler GLB Dosyaları Olarak Kaydediliyor ve LOD 5 Kopyalanıyor...")
    glb_filenames = []
    
    # --- A. LOD 1'den LOD 4'e kadar: Basitleştirilmiş Geometriyi Kaydet ---
    for i, mesh in enumerate(lod_meshes_to_export):
        lod_index = i + 1 
        lod_filename = f"model_LOD{lod_index}.glb"
        glb_path = os.path.join(output_dir, lod_filename)
        
        # Sadece basitleştirilmiş geometriyi içeren küçük GLB'yi dışa aktar
        try:
            mesh.export(glb_path, file_type='glb')
        except Exception as e:
            raise RuntimeError(f"GLB Yazma Hatası ({lod_filename}): {e}")
            
        glb_filenames.append(lod_filename)
        update_status(f"  > Kaydedildi: {lod_filename}")

    # --- B. LOD 5: Orijinal Dosyayı Kopyala ---
    final_lod_filename = "model_LOD5.glb"
    final_lod_path = os.path.join(output_dir, final_lod_filename)
    
    # Orijinal dosyanın tüm içeriğini (geometri, doku, materyal, vb.) LOD 5 olarak kopyala
    shutil.copy2(glb_filepath, final_lod_path)
    
    glb_filenames.append(final_lod_filename)
    update_status(f"  > Kopyalandı (Orijinal Boyut): {final_lod_filename}")
    
    # 5. Tileset JSON'u Oluştur
    tileset_path = create_hlod_tileset(glb_filenames, bounding_box, lod_levels, output_dir)

    update_status(f"Dönüşüm Tamamlandı: {os.path.basename(tileset_path)}")