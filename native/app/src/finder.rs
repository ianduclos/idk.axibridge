//! Opening a `.axibridge` document from Finder (`native/DOCUMENT.md` risk H5). winit delivers no open-file event and
//! its own application delegate must stay winit's (it panics when another is set), so this app installs an Apple
//! Event handler for Open Documents (`kAEOpenDocuments`), the route AppKit documents for it.
//!
//! When: AppKit sends the launch document as an Open Documents event inside `finishLaunching`, after
//! `NSApplicationWillFinishLaunchingNotification`. [`install`], called at the top of `main`, makes an observer object and
//! asks the notification centre to tell it when launching is about to finish; at that moment it installs the handler
//! (`NSAppleEventManager`), as AppKit says to. A document opened while the app runs arrives the same way. The paths wait
//! in a queue the window takes each pass ([`take`]) and opens as File > Open does (the unkept-work question first).

use std::path::PathBuf;
use std::sync::Mutex;

use objc2::rc::Retained;
use objc2::runtime::{AnyObject, NSObject, NSObjectProtocol};
use objc2::{ClassType, MainThreadMarker, MainThreadOnly, define_class, msg_send, sel};
use objc2_app_kit::NSApplicationWillFinishLaunchingNotification;
use objc2_foundation::{NSAppleEventDescriptor, NSAppleEventManager, NSNotification, NSNotificationCenter, NSString, NSURL};

static OPENED: Mutex<Vec<PathBuf>> = Mutex::new(Vec::new());
static RECEIVED: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
static INSTALLED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// Four-character Apple Event codes: `kCoreEventClass` ('aevt'), `kAEOpenDocuments` ('odoc'), `keyDirectObject`.
const AEVT: u32 = u32::from_be_bytes(*b"aevt");
const ODOC: u32 = u32::from_be_bytes(*b"odoc");
const DIRECT: u32 = u32::from_be_bytes(*b"----");

fn path_of(d: &NSAppleEventDescriptor) -> Option<PathBuf> {
    let s = d.stringValue()?.to_string();
    if s.starts_with("file://") {
        let url = NSURL::URLWithString(&NSString::from_str(&s))?;
        return url.path().map(|p| PathBuf::from(p.to_string()));
    }
    Some(PathBuf::from(s))
}

define_class!(
    #[unsafe(super(NSObject))]
    #[thread_kind = MainThreadOnly]
    #[name = "AxiBridgeNativeOpenDocuments"]
    struct Observer;

    unsafe impl NSObjectProtocol for Observer {}

    impl Observer {
        /// Launching is about to finish: the Open Documents handler goes in now, before AppKit sends the launch
        /// document (AppKit's documented moment for it). winit's own application delegate is left as it is.
        #[unsafe(method(axibridgeWillFinishLaunching:))]
        fn will_finish(&self, _note: &NSNotification) {
            let manager = NSAppleEventManager::sharedAppleEventManager();
            let me: &AnyObject = self.as_ref();
            let _: () = unsafe {
                msg_send![&*manager, setEventHandler: me, andSelector: sel!(axibridgeOpenDocuments:withReplyEvent:), forEventClass: AEVT, andEventID: ODOC]
            };
            INSTALLED.store(true, std::sync::atomic::Ordering::Relaxed);
        }

        #[unsafe(method(axibridgeOpenDocuments:withReplyEvent:))]
        fn open_documents(&self, event: &NSAppleEventDescriptor, _reply: &NSAppleEventDescriptor) {
            let list: Option<Retained<NSAppleEventDescriptor>> = unsafe { msg_send![event, paramDescriptorForKeyword: DIRECT] };
            let Some(list) = list else { return };
            let n = list.numberOfItems();
            let mut found = Vec::new();
            if n == 0 {
                found.extend(path_of(&list));
            }
            for i in 1..=n {
                if let Some(d) = list.descriptorAtIndex(i) {
                    found.extend(path_of(&d));
                }
            }
            RECEIVED.fetch_add(found.len() as u32, std::sync::atomic::Ordering::Relaxed);
            OPENED.lock().unwrap_or_else(std::sync::PoisonError::into_inner).extend(found);
        }
    }
);

thread_local! {
    static OBSERVER: std::cell::OnceCell<Retained<Observer>> = const { std::cell::OnceCell::new() };
}

/// At the top of `main`, on the main thread: the observer, waiting for launching to finish.
pub fn install() {
    let Some(mtm) = MainThreadMarker::new() else { return };
    let observer: Retained<Observer> = unsafe { msg_send![Observer::alloc(mtm), init] };
    unsafe {
        NSNotificationCenter::defaultCenter().addObserver_selector_name_object(
            &observer,
            sel!(axibridgeWillFinishLaunching:),
            Some(NSApplicationWillFinishLaunchingNotification),
            None,
        );
    }
    OBSERVER.with(|o| {
        let _ = o.set(observer);
    });
}

/// The documents Finder asked to open since the last pass, oldest first.
pub fn take() -> Vec<PathBuf> {
    std::mem::take(&mut *OPENED.lock().unwrap_or_else(std::sync::PoisonError::into_inner))
}

/// For `ui.inspect`: whether the Open Documents handler is installed, and how many paths it has received.
pub fn report() -> serde_json::Value {
    serde_json::json!({"handler": INSTALLED.load(std::sync::atomic::Ordering::Relaxed), "received": RECEIVED.load(std::sync::atomic::Ordering::Relaxed)})
}

/// `app.open_urls {paths}` (the check): an Open Documents Apple Event built here and handed to the installed handler,
/// as AppKit hands it over after a double click in Finder (which a script cannot do without the app in front of Ian).
pub fn simulate(paths: &[String]) -> Result<(), String> {
    if !INSTALLED.load(std::sync::atomic::Ordering::Relaxed) {
        return Err("the Open Documents handler is not installed".into());
    }
    let list = NSAppleEventDescriptor::listDescriptor();
    for p in paths {
        let url = NSURL::fileURLWithPath(&NSString::from_str(p));
        let text = url.absoluteString().ok_or("a path that is not a URL")?;
        list.insertDescriptor_atIndex(&NSAppleEventDescriptor::descriptorWithString(&text), 0);
    }
    let class = NSAppleEventDescriptor::class();
    let none: Option<&NSAppleEventDescriptor> = None;
    let event: Retained<NSAppleEventDescriptor> =
        unsafe { msg_send![class, appleEventWithEventClass: AEVT, eventID: ODOC, targetDescriptor: none, returnID: -1i16, transactionID: 0i32] };
    let _: () = unsafe { msg_send![&*event, setParamDescriptor: &*list, forKeyword: DIRECT] };
    OBSERVER.with(|o| {
        let observer = o.get().ok_or("no observer")?;
        let _: () = unsafe { msg_send![&**observer, axibridgeOpenDocuments: &*event, withReplyEvent: &*event] };
        Ok(())
    })
}
