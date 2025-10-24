import os
import re
import requests
import img2pdf
from PIL import Image
from bs4 import BeautifulSoup
from urllib.parse import urljoin

# --- CONFIGURACIÓN ---
BASE_URL = "http://www.childrenslibrary.org/"
# --------------------

def clear_screen():
    """Limpia la pantalla de la terminal."""
    os.system('cls' if os.name == 'nt' else 'clear')

def get_soup(url, session):
    """Obtiene y parsea una URL, devolviendo un objeto BeautifulSoup."""
    try:
        response = session.get(url, headers={'User-Agent': 'Mozilla/5.0'})
        response.raise_for_status()
        return BeautifulSoup(response.content, 'html.parser')
    except requests.exceptions.RequestException as e:
        print(f"\n[ERROR] No se pudo acceder a la URL: {url}\nError: {e}")
        return None

def display_menu_and_get_choice(options, title):
    """Muestra un menú numerado y devuelve la opción elegida por el usuario."""
    clear_screen()
    print(f"--- {title} ---")
    if not options:
        print("No se encontraron opciones.")
        return None

    for i, option in enumerate(options):
        print(f"  {i+1:2d}. {option['name']}")
    print("\n   0. Volver al menú anterior / Salir")
    
    while True:
        choice = input("\nElige una opción: ").strip()
        if choice.isdigit() and 0 <= int(choice) <= len(options):
            return int(choice)
        else:
            print("Opción no válida. Por favor, introduce un número de la lista.")

def get_book_selection(books):
    """Muestra una lista de libros y permite al usuario seleccionar uno o más."""
    while True:
        print("\nIntroduce los números de los libros a descargar (ej: 1, 5, 12), 'todo' o '0' para volver.")
        choice = input("Selección: ").strip().lower()

        if choice == 'todo':
            return books
        if choice == '0':
            return []
        
        try:
            indices = sorted(list(set([int(i.strip()) - 1 for i in choice.split(',')])))
            if all(0 <= i < len(books) for i in indices):
                return [books[i] for i in indices]
            else:
                print("Número(s) fuera de rango. Inténtalo de nuevo.")
        except ValueError:
            print("Entrada no válida. Asegúrate de usar números y comas.")

def download_book(book_info, session, output_dir):
    """Descarga todas las imágenes de un libro y las compila en un PDF."""
    book_page_url = book_info['url']
    
    print(f"\n--- Preparando descarga para: '{book_info['name']}' ---")
    index_soup = get_soup(book_page_url, session)
    if not index_soup: return

    authors_list = [li.get_text(separator=' ').strip().replace('(Author)', '').replace('(Illustrator)', '').strip() for li in index_soup.select('div.contentheadingoffset > ul > li')]
    author_str = "; ".join(authors_list) if authors_list else "Autor Desconocido"
    
    safe_title = re.sub(r'[\\/*?:"<>|\n\r]', "", book_info['name'])
    safe_authors = re.sub(r'[\\/*?:"<>|\n\r]', "", author_str)
    pdf_filename = os.path.join(output_dir, f"{safe_title} - {safe_authors}.pdf")

    if os.path.exists(pdf_filename):
        print(f"  [OMITIDO] El archivo '{os.path.basename(pdf_filename)}' ya existe.")
        return

    reader_link = index_soup.find('a', string=re.compile(r'Read with ICDL Reader'))
    if not reader_link or not reader_link.get('href'):
        print(f"  [ERROR] No se encontró el enlace al lector para '{book_info['name']}'.")
        return

    reader_url = urljoin(book_page_url, reader_link['href'])
    reader_soup = get_soup(reader_url, session)
    if not reader_soup: return

    page_links = [a['href'] for a in reader_soup.select('div[style*="text-align:center"] > a[href*="page"]')]
    
    if not page_links:
        print(f"  [ERROR] No se encontraron enlaces a las páginas para '{book_info['name']}'.")
        return
        
    print(f"  Se encontraron {len(page_links)} páginas. Descargando...")
    temp_dir = os.path.join(output_dir, f"TEMP_{re.sub(r'[^a-zA-Z0-9]', '', book_info['name'])}")
    os.makedirs(temp_dir, exist_ok=True)
    
    downloaded_paths = []
    for i, page_href in enumerate(page_links):
        page_url = urljoin(reader_url, page_href)
        page_soup = get_soup(page_url, session)
        if not page_soup: continue
        
        img_tag = page_soup.select_one('div[style*="text-align:center"] > img')
        if not img_tag or not img_tag.get('src'):
            print(f"\n  [ADVERTENCIA] No se encontró la etiqueta de imagen en la página {i+1}.")
            continue
            
        img_url = urljoin(page_url, img_tag['src'])
        
        try:
            img_response = session.get(img_url, stream=True)
            img_response.raise_for_status()
            path = os.path.join(temp_dir, f"{i+1:04d}.jpg")
            with Image.open(img_response.raw) as img:
                if img.mode in ('RGBA', 'P'): img = img.convert('RGB')
                img.save(path, "jpeg")
            downloaded_paths.append(path)
            print(f"\r  Descargando página {i+1}/{len(page_links)}...", end="")
        except Exception as e:
            print(f"\n  [ADVERTENCIA] No se pudo descargar la página {i+1} ({img_url}): {e}")

    if downloaded_paths:
        print(f"\n  Creando PDF: '{os.path.basename(pdf_filename)}'...")
        with open(pdf_filename, "wb") as f:
            f.write(img2pdf.convert(downloaded_paths))
        print("  ¡PDF creado con éxito!")
    else:
        print("\n  [ERROR] No se descargó ninguna página, no se puede crear el PDF.")
    
    print("  Limpiando archivos temporales...")
    for path in downloaded_paths:
        if os.path.exists(path): os.remove(path)
    if os.path.exists(temp_dir):
        try:
            os.rmdir(temp_dir)
        except OSError:
            pass

def main_loop():
    """Bucle principal de la aplicación interactiva."""
    session = requests.Session()
    navigation_stack = []
    current_url = BASE_URL
    output_dir = "ICDL_Downloads"
    os.makedirs(output_dir, exist_ok=True)

    clear_screen()
    print("--- Bienvenido al Descargador de la International Children's Digital Library ---")
    print(f"Los libros se guardarán en la carpeta: '{os.path.abspath(output_dir)}'")
    input("\nPresiona Enter para comenzar...")

    while True:
        soup = get_soup(current_url, session)
        if not soup:
            if not navigation_stack: break
            current_url = navigation_stack.pop()
            continue

        title = soup.find('h2').text.strip() if soup.find('h2') else "Menú Principal"
        
        if current_url == BASE_URL:
            options_list = soup.select('div#body > a[href*="library/"]')
        else:
            options_list = soup.select('div.contentheadingoffset ol li a')

        if not options_list:
            print("No se encontraron más opciones o libros en esta página.")
            input("Presiona Enter para volver...")
            if not navigation_stack: break
            current_url = navigation_stack.pop()
            continue
        
        options = [{'name': a.text.strip(), 'url': urljoin(current_url, a['href'])} for a in options_list]
        is_book_list = all('books/' in opt['url'] for opt in options)

        if is_book_list:
            clear_screen()
            print(f"--- {title} ---")
            for i, book in enumerate(options):
                print(f"  {i+1:2d}. {book['name']}")

            books_to_download = get_book_selection(options)
            if books_to_download:
                for book in books_to_download:
                    download_book(book, session, output_dir)
                input("\nDescarga(s) completada(s). Presiona Enter para volver al menú anterior...")
            
            if not navigation_stack: break
            current_url = navigation_stack.pop()
        else:
            choice = display_menu_and_get_choice(options, title)
            if choice == 0:
                if not navigation_stack: break
                current_url = navigation_stack.pop()
                continue
            
            selected_option = options[choice - 1]
            navigation_stack.append(current_url)
            current_url = selected_option['url']

    print("\n¡Gracias por usar el descargador! Hasta pronto.")

if __name__ == "__main__":
    main_loop()
