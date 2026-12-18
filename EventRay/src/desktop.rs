// The small runtime ABI surface used for windowing and vector overlays.
use crate::render::{cairo_image_surface_create_for_data, cairo_surface_destroy};
use std::ffi::{c_void, CStr, CString};
type Ptr = *mut c_void;
extern "C" {
    fn SDL_Init(flags: u32) -> i32;
    fn SDL_Quit();
    fn SDL_GetError() -> *const i8;
    fn SDL_CreateWindow(title: *const i8, x: i32, y: i32, w: i32, h: i32, flags: u32) -> Ptr;
    fn SDL_SetWindowMinimumSize(window: Ptr, w: i32, h: i32);
    fn SDL_SetWindowSize(window: Ptr, w: i32, h: i32);
    fn SDL_GetWindowSize(window: Ptr, w: *mut i32, h: *mut i32);
    fn SDL_SetWindowFullscreen(window: Ptr, mode: u32) -> i32;
    fn SDL_CreateRenderer(window: Ptr, index: i32, flags: u32) -> Ptr;
    fn SDL_CreateTexture(renderer: Ptr, fmt: u32, access: i32, w: i32, h: i32) -> Ptr;
    fn SDL_UpdateTexture(texture: Ptr, rect: Ptr, pixels: *const u32, stride: i32) -> i32;
    fn SDL_RenderCopy(renderer: Ptr, texture: Ptr, src: Ptr, dst: Ptr) -> i32;
    fn SDL_RenderReadPixels(
        renderer: Ptr,
        rect: Ptr,
        fmt: u32,
        pixels: *mut u32,
        stride: i32,
    ) -> i32;
    fn SDL_RenderPresent(renderer: Ptr);
    fn SDL_DestroyTexture(texture: Ptr);
    fn SDL_DestroyRenderer(renderer: Ptr);
    fn SDL_DestroyWindow(window: Ptr);
    fn SDL_PollEvent(event: *mut Event) -> i32;
    fn SDL_PushEvent(event: *mut Event) -> i32;
    fn SDL_ShowCursor(toggle: i32) -> i32;
    fn cairo_create(surface: Ptr) -> Ptr;
    fn cairo_destroy(cr: Ptr);
    fn cairo_set_source_rgba(cr: Ptr, r: f64, g: f64, b: f64, a: f64);
    fn cairo_set_line_width(cr: Ptr, width: f64);
    fn cairo_rectangle(cr: Ptr, x: f64, y: f64, w: f64, h: f64);
    fn cairo_fill(cr: Ptr);
    fn cairo_stroke(cr: Ptr);
    fn cairo_move_to(cr: Ptr, x: f64, y: f64);
    fn cairo_line_to(cr: Ptr, x: f64, y: f64);
    fn cairo_new_path(cr: Ptr);
    fn cairo_arc(cr: Ptr, x: f64, y: f64, r: f64, a: f64, b: f64);
    fn cairo_select_font_face(cr: Ptr, name: *const i8, slant: i32, weight: i32);
    fn cairo_set_font_size(cr: Ptr, size: f64);
    fn cairo_show_text(cr: Ptr, text: *const i8);
    fn cairo_save(cr: Ptr);
    fn cairo_restore(cr: Ptr);
    fn cairo_translate(cr: Ptr, x: f64, y: f64);
    fn cairo_scale(cr: Ptr, x: f64, y: f64);
    fn cairo_set_source_surface(cr: Ptr, s: Ptr, x: f64, y: f64);
    fn cairo_paint(cr: Ptr);
    fn cairo_clip(cr: Ptr);
}
const NULL: Ptr = std::ptr::null_mut();
const ARGB: u32 = 0x16362004;
fn error() -> String {
    unsafe {
        CStr::from_ptr(SDL_GetError())
            .to_string_lossy()
            .into_owned()
    }
}
#[repr(C, align(8))]
#[derive(Default)]
pub struct Event(pub [i32; 14]);
pub fn poll() -> Option<Event> {
    let mut ev = Event::default();
    if unsafe { SDL_PollEvent(&mut ev) } > 0 {
        Some(ev)
    } else {
        None
    }
}
pub fn inject(kind: i32, x: i32, y: i32) {
    let mut ev = Event::default();
    ev.0[0] = kind;
    ev.0[4] = 1;
    ev.0[5] = x;
    ev.0[6] = y;
    unsafe {
        SDL_PushEvent(&mut ev);
    }
}
pub struct Window {
    window: Ptr,
    renderer: Ptr,
    tex: Ptr,
    size: (i32, i32),
}
impl Window {
    pub fn new(hidden: bool) -> Result<Self, String> {
        unsafe {
            if SDL_Init(32) != 0 {
                return Err(error());
            }
            let win = SDL_CreateWindow(
                b"EVENT HORIZON   /   EventRay 4 Studio\0".as_ptr().cast(),
                0x2fff0000,
                0x2fff0000,
                1240,
                680,
                32 | if hidden { 8 } else { 4 },
            );
            if win.is_null() {
                return Err(error());
            }
            SDL_SetWindowMinimumSize(win, 1040, 600);
            let renderer = SDL_CreateRenderer(win, -1, 0);
            if renderer.is_null() {
                return Err(error());
            }
            Ok(Self {
                window: win,
                renderer,
                tex: NULL,
                size: (0, 0),
            })
        }
    }
    pub fn size(&self) -> (i32, i32) {
        let (mut w, mut h) = (0, 0);
        unsafe {
            SDL_GetWindowSize(self.window, &mut w, &mut h);
        }
        (w, h)
    }
    pub fn resize(&self, w: i32, h: i32) {
        unsafe {
            SDL_SetWindowSize(self.window, w, h);
        }
    }
    pub fn full(&self, enable: bool) -> Result<(), String> {
        unsafe {
            if SDL_SetWindowFullscreen(self.window, if enable { 0x1001 } else { 0 }) != 0 {
                return Err(error());
            }
            SDL_ShowCursor((!enable) as i32);
            Ok(())
        }
    }
    pub fn present(&mut self, mut canvas: Canvas, capture: Option<&str>) -> Result<(), String> {
        unsafe {
            let (w, h) = (canvas.w, canvas.h);
            if self.size != (w, h) {
                if !self.tex.is_null() {
                    SDL_DestroyTexture(self.tex);
                }
                self.tex = SDL_CreateTexture(self.renderer, ARGB, 1, w, h);
                if self.tex.is_null() {
                    return Err(error());
                }
                self.size = (w, h);
            }
            if SDL_UpdateTexture(self.tex, NULL, canvas.pixels.as_ptr(), w * 4) != 0
                || SDL_RenderCopy(self.renderer, self.tex, NULL, NULL) != 0
            {
                return Err(error());
            }
            if let Some(path) = capture {
                let mut ww = 0;
                let mut hh = 0;
                extern "C" {
                    fn SDL_GetRendererOutputSize(r: Ptr, w: *mut i32, h: *mut i32) -> i32;
                }
                if SDL_GetRendererOutputSize(self.renderer, &mut ww, &mut hh) != 0
                    || ww != w
                    || hh != h
                {
                    return Err("Capture size changed".into());
                }
                if SDL_RenderReadPixels(
                    self.renderer,
                    NULL,
                    ARGB,
                    canvas.pixels.as_mut_ptr(),
                    w * 4,
                ) != 0
                {
                    return Err(error());
                }
                crate::render::save(path, &canvas.pixels, w as usize, h as usize)?;
            }
            SDL_RenderPresent(self.renderer);
            Ok(())
        }
    }
}
impl Drop for Window {
    fn drop(&mut self) {
        unsafe {
            SDL_DestroyTexture(self.tex);
            SDL_DestroyRenderer(self.renderer);
            SDL_DestroyWindow(self.window);
            SDL_Quit();
        }
    }
}
pub struct Canvas {
    pixels: Vec<u32>,
    cr: Ptr,
    pub w: i32,
    pub h: i32,
}
impl Drop for Canvas {
    fn drop(&mut self) {
        unsafe { cairo_destroy(self.cr) }
    }
}
impl Canvas {
    pub fn new(w: i32, h: i32) -> Self {
        unsafe {
            let mut pixels = vec![0xff07090c; (w * h) as usize];
            let s = cairo_image_surface_create_for_data(pixels.as_mut_ptr().cast(), 1, w, h, 4 * w);
            let cr = cairo_create(s);
            cairo_surface_destroy(s);
            Self { pixels, cr, w, h }
        }
    }
    fn color(&self, rgb: u32) {
        unsafe {
            cairo_set_source_rgba(
                self.cr,
                (rgb >> 16) as f64 / 255.,
                ((rgb >> 8) & 255) as f64 / 255.,
                (rgb & 255) as f64 / 255.,
                1.,
            );
        }
    }
    pub fn rect(&self, x: i32, y: i32, w: i32, h: i32, color: u32) {
        unsafe {
            self.color(color);
            cairo_rectangle(self.cr, x as f64, y as f64, w as f64, h as f64);
            cairo_fill(self.cr);
        }
    }
    pub fn circle(&self, x: i32, y: i32, r: f64, color: u32, solid: bool) {
        unsafe {
            self.color(color);
            cairo_new_path(self.cr);
            cairo_arc(self.cr, x as f64, y as f64, r, 0., 6.284);
            if solid {
                cairo_fill(self.cr);
            } else {
                cairo_set_line_width(self.cr, 1.5);
                cairo_stroke(self.cr);
            }
        }
    }
    pub fn line(&self, x: i32, y: i32, x1: i32, y1: i32, color: u32, width: f64) {
        unsafe {
            self.color(color);
            cairo_set_line_width(self.cr, width);
            cairo_move_to(self.cr, x as f64, y as f64);
            cairo_line_to(self.cr, x1 as f64, y1 as f64);
            cairo_stroke(self.cr);
        }
    }
    pub fn text(&self, x: i32, y: i32, size: i32, color: u32, text: &str) {
        unsafe {
            let bold = size >= 13;
            let font = if size <= 11 {
                b"DejaVu Sans Mono\0".as_slice()
            } else {
                b"Lato\0".as_slice()
            };
            cairo_select_font_face(self.cr, font.as_ptr().cast(), 0, bold as i32);
            cairo_set_font_size(self.cr, size as f64);
            self.color(color);
            cairo_move_to(self.cr, x as f64, y as f64);
            let text = CString::new(text).unwrap();
            cairo_show_text(self.cr, text.as_ptr());
        }
    }
    pub fn image(&self, buf: &[u32], w: usize, h: usize, x: i32, y: i32, dw: i32, dh: i32) {
        unsafe {
            assert_eq!(buf.len(), w * h);
            let s = cairo_image_surface_create_for_data(
                buf.as_ptr() as *mut u8,
                1,
                w as i32,
                h as i32,
                (w * 4) as i32,
            );
            cairo_save(self.cr);
            cairo_rectangle(self.cr, x as f64, y as f64, dw as f64, dh as f64);
            cairo_clip(self.cr);
            cairo_translate(self.cr, x as f64, y as f64);
            cairo_scale(self.cr, dw as f64 / w as f64, dh as f64 / h as f64);
            cairo_set_source_surface(self.cr, s, 0., 0.);
            cairo_paint(self.cr);
            cairo_restore(self.cr);
            cairo_surface_destroy(s);
        }
    }
}
