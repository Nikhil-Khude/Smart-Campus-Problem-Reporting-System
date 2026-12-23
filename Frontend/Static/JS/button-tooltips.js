(() => {
    const descriptions = {
        "sign out": "Sign out of your Smart Campus account.",
        "notifications": "View recent updates on your reports.",
        "report an issue": "Open the form to report a campus issue.",
        "save for later": "Save your report draft in this browser.",
        "submit report": "Send your issue report to the campus team.",
        "filter": "Show reports matching the selected filters.",
        "mark under review": "Move this report to the review stage.",
        "reject report": "Mark this report as rejected.",
        "assign report": "Assign this report to a campus worker.",
        "update assignment": "Save the updated worker assignment.",
        "start work": "Mark this task as in progress.",
        "mark resolved": "Mark this task as completed.",
        "open worker form": "Open the form for approving a worker email.",
        "close add worker form": "Close the worker approval form.",
        "add worker email": "Approve this email for worker account setup.",
        "back to reports": "Return to the report list.",
        "sign in": "Sign in with your selected role.",
        "create account": "Create a student account.",
        "create worker account": "Complete your worker account setup.",
        "send reset instructions": "Request password reset instructions by email.",
        "save new password": "Save your new password.",
        "close notification": "Dismiss this message."
    };
    const selector = 'button, input[type="submit"], input[type="button"], input[type="file"], a.button, a.icon-button';

    function addTooltip(control) {
        if (control.hasAttribute("title")) return;
        if (control.matches('input[type="file"]')) {
            control.title = "Choose a file to attach.";
            return;
        }
        if (control.classList.contains("toggle-password")) {
            control.title = "Show or hide the password.";
            return;
        }
        const label = (control.getAttribute("aria-label") || (control.matches("input") ? control.value : control.textContent) || "")
            .toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, " ").replace(/\s+/g, " ").trim();
        if (descriptions[label]) {
            control.title = descriptions[label];
        } else if (label) {
            control.title = label.charAt(0).toUpperCase() + label.slice(1);
        }
    }

    function scan(root) {
        if (root.nodeType !== 1 && root.nodeType !== 9) return;
        if (root.nodeType === 1 && root.matches(selector)) addTooltip(root);
        root.querySelectorAll(selector).forEach(addTooltip);
    }

    function start() {
        scan(document);
        new MutationObserver(records => {
            records.forEach(record => record.addedNodes.forEach(scan));
        }).observe(document.body, { childList: true, subtree: true });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start, { once: true });
    } else {
        start();
    }
})();
