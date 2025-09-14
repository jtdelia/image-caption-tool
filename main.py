import argparse
import os
from pathlib import Path
from PIL import Image
import gradio as gr


def save_caption(image_path, caption, trigger_words=""):
    """Save caption to text file with same name as image (for CLI mode)"""
    image_path = Path(image_path)
    caption_path = image_path.with_suffix('.txt')
    
    full_caption = f"{trigger_words} {caption}".strip()
    with open(caption_path, 'w') as f:
        f.write(full_caption)
    return caption_path


def get_image_files(directory):
    """Get all image files from directory"""
    extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff'}
    return [f for f in Path(directory).iterdir() 
            if f.suffix.lower() in extensions]


def cli_mode(args):
    """Command line interface for captioning"""
    if args.dir:
        image_files = get_image_files(args.dir)
    elif args.files:
        image_files = [Path(f) for f in args.files]
    else:
        print("Error: Specify --dir or --files")
        return
    
    trigger_words = args.trigger or ""
    
    for image_path in image_files:
        print(f"\nCaptioning: {image_path.name}")
        try:
            img = Image.open(image_path)
            print(f"Size: {img.size}")
            caption = input("Enter caption: ")
            if caption.strip():
                saved_path = save_caption(image_path, caption, trigger_words)
                print(f"Saved: {saved_path}")
        except Exception as e:
            print(f"Error processing {image_path}: {e}")


def web_interface():
    """Gradio web interface"""
    def process_images(files, trigger_words):
        if not files:
            return "No files uploaded", [], 0, 0
        
        results = []
        original_dir = None
        
        for file_path in files:
            try:
                print(f"Debug - file_path type: {type(file_path)}")
                print(f"Debug - file_path value: {file_path}")
                
                if isinstance(file_path, str):
                    # When type="filepath", we get string paths
                    img = Image.open(file_path)
                    orig_name = Path(file_path).name
                    
                    results.append({
                        "path": file_path,
                        "original_name": orig_name,
                        "original_dir": None,
                        "image": img,
                        "caption": ""
                    })
                else:
                    # Fallback for file objects
                    img = Image.open(file_path.name if hasattr(file_path, 'name') else file_path)
                    orig_name = getattr(file_path, 'orig_name', Path(file_path.name).name) if hasattr(file_path, 'name') else "unknown"
                    
                    results.append({
                        "path": file_path.name if hasattr(file_path, 'name') else file_path,
                        "original_name": orig_name,
                        "original_dir": None,
                        "image": img,
                        "caption": ""
                    })
            except Exception as e:
                print(f"Error processing file: {e}")
                results.append({"error": f"Error loading file: {e}"})
        
        status_msg = f"Loaded {len(results)} images. Specify save directory or leave empty to save next to uploaded files."
        return status_msg, results, 0, len(results)
    
    def save_all_captions(image_data, all_captions, trigger_words, save_directory=None):
        if not image_data:
            return "No image data"
        if not all_captions:
            return "No captions data"
        
        saved_count = 0
        errors = []
        
        for i, data in enumerate(image_data):
            if "original_name" not in data:
                continue
                
            caption = all_captions[i] if i < len(all_captions) else ""
            if caption and caption.strip():
                try:
                    # Use save_directory or try to use the file's directory
                    if save_directory and save_directory.strip():
                        target_dir = save_directory.strip()
                    else:
                        # Try to use the directory of the temp file as fallback
                        temp_path = Path(data["path"])
                        target_dir = str(temp_path.parent)
                        print(f"Using temp directory: {target_dir}")
                    
                    # Create caption filename
                    original_name = Path(data["original_name"])
                    caption_filename = f"{original_name.stem}.txt"
                    caption_path = Path(target_dir) / caption_filename
                    
                    # Save caption
                    full_caption = f"{trigger_words} {caption}".strip()
                    caption_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    with open(caption_path, 'w') as f:
                        f.write(full_caption)
                    
                    saved_count += 1
                    print(f"Saved: {caption_path}")
                    
                except Exception as e:
                    error_msg = f"Error saving {data.get('original_name', 'unknown')}: {e}"
                    print(error_msg)
                    errors.append(error_msg)
        
        if saved_count == 0:
            return "No captions were saved. Check that you have entered captions and optionally specify a save directory."
        
        result = f"Saved {saved_count} captions"
        if errors:
            result += f". Errors: {'; '.join(errors[:3])}"
        return result
    
    def show_page(image_data, all_captions, page_num, images_per_page=12):
        if not image_data:
            return [], [], False, False
        
        start_idx = page_num * images_per_page
        end_idx = min(start_idx + images_per_page, len(image_data))
        page_data = image_data[start_idx:end_idx]
        
        images = []
        caption_updates = []
        
        for i, item in enumerate(page_data):
            if "image" in item:
                images.append(item["image"])
                caption_idx = start_idx + i
                caption_value = all_captions[caption_idx] if caption_idx < len(all_captions) else ""
                display_name = item.get('original_name', Path(item['path']).name)
                caption_updates.append(gr.update(
                    visible=True, 
                    label=f"Caption for {Path(display_name).name}",
                    value=caption_value
                ))
        
        # Hide unused caption boxes
        for i in range(len(page_data), images_per_page):
            caption_updates.append(gr.update(visible=False, value=""))
        
        has_prev = page_num > 0
        has_next = end_idx < len(image_data)
        
        return images, caption_updates, has_prev, has_next
    
    def update_captions_state(all_captions, current_page, *current_page_captions):
        """Update the global captions state with current page values"""
        start_idx = current_page * 12
        new_captions = list(all_captions) if all_captions else []
        
        # Extend list if needed
        while len(new_captions) < start_idx + 12:
            new_captions.append("")
        
        # Update with current page captions
        for i, caption in enumerate(current_page_captions[:12]):
            if caption is not None:
                new_captions[start_idx + i] = caption
        
        return new_captions
    
    with gr.Blocks(title="Image Caption Tool") as app:
        gr.Markdown("# Image Caption Tool")
        
        with gr.Row():
            files = gr.File(file_count="multiple", file_types=["image"], type="filepath")
            with gr.Column():
                trigger_words = gr.Textbox(label="Trigger Words/Tags", placeholder="Optional words to add to all captions")
                with gr.Row():
                    save_dir = gr.Textbox(label="Save Directory", placeholder="Select directory or enter path", scale=4)
                    browse_btn = gr.Button("Browse", scale=1)
                dir_picker = gr.File(label="Select Directory", file_count="single", file_types=None, visible=False)
        
        load_btn = gr.Button("Load Images")
        status = gr.Textbox(label="Status", interactive=False)
        
        image_data = gr.State([])
        current_page = gr.State(0)
        total_images = gr.State(0)
        all_captions = gr.State([])
        
        # Pagination controls
        with gr.Row():
            prev_btn = gr.Button("← Previous", visible=False)
            page_info = gr.Textbox(label="Page", interactive=False, visible=False)
            next_btn = gr.Button("Next →", visible=False)
        
        # Image and caption pairs in 3x4 grid (12 per page)
        image_caption_pairs = []
        for row in range(4):
            with gr.Row():
                for col in range(3):
                    i = row * 3 + col
                    with gr.Column(visible=False) as column:
                        img = gr.Image(label=f"Image {i+1}", height=200, width=200)
                        caption = gr.Textbox(label="Caption", placeholder="Enter caption...", lines=2)
                        image_caption_pairs.append((column, img, caption))
        
        save_btn = gr.Button("Save All Captions", visible=False)
        save_status = gr.Textbox(label="Save Status", interactive=False)
        
        def update_interface(files, trigger_words):
            status_msg, data, page, total = process_images(files, trigger_words)
            
            if not data:
                return [status_msg, data, page, total, []] + [gr.update(visible=False) for _ in range(21)]
            
            # Initialize empty captions for all images
            captions = [""] * len(data)
            
            # Show page controls if more than 12 images
            show_pagination = len(data) > 12
            
            # Get first page
            images, caption_updates, has_prev, has_next = show_page(data, captions, 0)
            
            updates = [status_msg, data, page, total, captions]
            
            # Pagination controls
            updates.extend([
                gr.update(visible=show_pagination and has_prev),
                gr.update(visible=show_pagination, value=f"Page 1 of {(len(data) + 11) // 12}"),
                gr.update(visible=show_pagination and has_next)
            ])
            
            # Image and caption pairs
            for i in range(12):
                if i < len(images):
                    updates.extend([
                        gr.update(visible=True),
                        images[i],
                        caption_updates[i]
                    ])
                else:
                    updates.extend([
                        gr.update(visible=False),
                        None,
                        gr.update(visible=False, value="")
                    ])
            
            # Save button
            updates.append(gr.update(visible=len(data) > 0))
            
            return updates
        
        def change_page(image_data, all_captions, current_page, direction, *current_captions):
            # Update captions state with current page values
            updated_captions = update_captions_state(all_captions, current_page, *current_captions)
            
            new_page = current_page + direction
            images, caption_updates, has_prev, has_next = show_page(image_data, updated_captions, new_page)
            
            updates = [new_page, updated_captions]
            
            # Pagination controls
            total_pages = (len(image_data) + 11) // 12
            updates.extend([
                gr.update(visible=has_prev),
                gr.update(value=f"Page {new_page + 1} of {total_pages}"),
                gr.update(visible=has_next)
            ])
            
            # Image and caption pairs
            for i in range(12):
                if i < len(images):
                    updates.extend([
                        gr.update(visible=True),
                        images[i],
                        caption_updates[i]
                    ])
                else:
                    updates.extend([
                        gr.update(visible=False),
                        None,
                        gr.update(visible=False, value="")
                    ])
            
            return updates
        
        def update_save_dir(file):
            if file and hasattr(file, 'name'):
                # Get directory from selected file
                dir_path = str(Path(file.name).parent)
                return gr.update(value=dir_path)
            return gr.update()
        
        def browse_directory():
            return gr.update(visible=True)
        
        def save_captions_wrapper(image_data, all_captions, current_page, trigger_words, save_directory, *current_captions):
            # Update captions state with current page values
            updated_captions = update_captions_state(all_captions, current_page, *current_captions)
            print(f"Save wrapper - Images: {len(image_data)}, Captions: {len(updated_captions)}, Current page: {current_page}")
            print(f"Updated captions: {updated_captions[:5]}...")  # Show first 5
            return save_all_captions(image_data, updated_captions, trigger_words, save_directory)
        
        # Event handlers
        load_btn.click(
            update_interface,
            inputs=[files, trigger_words],
            outputs=[status, image_data, current_page, total_images, all_captions, prev_btn, page_info, next_btn] +
                    [item for pair in image_caption_pairs for item in pair] + [save_btn]
        )
        
        prev_btn.click(
            lambda data, captions, page, *current: change_page(data, captions, page, -1, *current),
            inputs=[image_data, all_captions, current_page] + [pair[2] for pair in image_caption_pairs],
            outputs=[current_page, all_captions, prev_btn, page_info, next_btn] +
                    [item for pair in image_caption_pairs for item in pair]
        )
        
        next_btn.click(
            lambda data, captions, page, *current: change_page(data, captions, page, 1, *current),
            inputs=[image_data, all_captions, current_page] + [pair[2] for pair in image_caption_pairs],
            outputs=[current_page, all_captions, prev_btn, page_info, next_btn] +
                    [item for pair in image_caption_pairs for item in pair]
        )
        
        browse_btn.click(
            browse_directory,
            outputs=[dir_picker]
        )
        
        dir_picker.change(
            update_save_dir,
            inputs=[dir_picker],
            outputs=[save_dir]
        )
        
        save_btn.click(
            save_captions_wrapper,
            inputs=[image_data, all_captions, current_page, trigger_words, save_dir] + [pair[2] for pair in image_caption_pairs],
            outputs=[save_status]
        )
    
    return app


def main():
    parser = argparse.ArgumentParser(description="Image Caption Tool")
    parser.add_argument("--cli", action="store_true", help="Use command line interface")
    parser.add_argument("--dir", help="Directory containing images")
    parser.add_argument("--files", nargs="+", help="Specific image files")
    parser.add_argument("--trigger", help="Trigger words to add to all captions")
    
    args = parser.parse_args()
    
    if args.cli:
        cli_mode(args)
    else:
        app = web_interface()
        app.launch()


if __name__ == "__main__":
    main()
