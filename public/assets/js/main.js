// Small touches on top of the pages; every page works without them.

// The header gets a line under it once the page is scrolled (its data-scrolled: classes).
const header = document.querySelector('[data-site-header]');
if (header) {
    const update = () => header.toggleAttribute('data-scrolled', window.scrollY > 8);
    update();
    window.addEventListener('scroll', update, { passive: true });
}

// The menu button on phones and tablets: opens and closes the menu panel under the header.
// Without this script the button stays hidden and the menu links simply show in the header.
const menuToggle = document.querySelector('[data-menu-toggle]');
const siteMenu = document.querySelector('[data-site-nav]');
if (header && menuToggle && siteMenu) {
    const setOpen = (open) => {
        header.toggleAttribute('data-menu-open', open);
        menuToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        menuToggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    };
    header.setAttribute('data-menu-ready', '');
    menuToggle.hidden = false;
    menuToggle.addEventListener('click', () => setOpen(!header.hasAttribute('data-menu-open')));
    for (const link of siteMenu.querySelectorAll('a')) {
        link.addEventListener('click', () => setOpen(false));
    }
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && header.hasAttribute('data-menu-open')) {
            setOpen(false);
            menuToggle.focus();
        }
    });
    document.addEventListener('click', (event) => {
        if (header.hasAttribute('data-menu-open') && !header.contains(event.target)) setOpen(false);
    });
    window.matchMedia('(min-width: 64rem)').addEventListener('change', (event) => {
        if (event.matches) setOpen(false);
    });
}

// Fade-in on scroll: cards, timeline items and anything marked data-reveal that start below the
// screen are hidden (data-reveal="hidden") and fade in (data-reveal="shown") as they come into view.
// Skipped for visitors who ask for less motion; without this script everything simply shows.
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
if (!reduceMotion && 'IntersectionObserver' in window) {
    const observer = new IntersectionObserver((entries) => {
        for (const entry of entries) {
            if (entry.isIntersecting) {
                entry.target.setAttribute('data-reveal', 'shown');
                observer.unobserve(entry.target);
            }
        }
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });

    for (const element of document.querySelectorAll('main .card, main ol > li, main [data-reveal]')) {
        if (element.matches('.card') && element.parentElement && element.parentElement.matches('ol > li')) continue;
        if (element.getBoundingClientRect().top < window.innerHeight) continue;
        const siblings = element.parentElement ? Array.from(element.parentElement.children) : [element];
        element.style.animationDelay = (siblings.indexOf(element) % 3) * 90 + 'ms';
        element.setAttribute('data-reveal', 'hidden');
        observer.observe(element);
    }
}

// On the one-page site, the menu link of the section on screen is marked (aria-current="location").
const sectionLinks = Array.from(document.querySelectorAll('[data-site-nav] a[href^="/#"]'))
    .map((link) => ({ link, section: document.getElementById(link.getAttribute('href').slice(2)) }))
    .filter((item) => item.section);
if (sectionLinks.length) {
    const markCurrent = () => {
        let current = sectionLinks[0];
        for (const item of sectionLinks) {
            if (item.section.getBoundingClientRect().top <= 140) current = item;
        }
        if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) {
            current = sectionLinks[sectionLinks.length - 1];
        }
        for (const item of sectionLinks) {
            if (item === current) item.link.setAttribute('aria-current', 'location');
            else item.link.removeAttribute('aria-current');
        }
    };
    markCurrent();
    window.addEventListener('scroll', markCurrent, { passive: true });
}

// The current year wherever data-year is (the copyright line).
for (const element of document.querySelectorAll('[data-year]')) {
    element.textContent = String(new Date().getFullYear());
}
