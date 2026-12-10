/* ==========================================================================
   StyleKart Interactive Storefront Script
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  // 1. Mobile Navigation Drawer Toggle
  const header = document.getElementById("skHeader");
  const mobileToggle = document.getElementById("skMobileToggle");
  if (header && mobileToggle) {
    mobileToggle.addEventListener("click", () => {
      header.classList.toggle("mobile-open");
    });
  }

  // 2. Account Dropdown Click Support for Touch Devices
  const accountBtn = document.getElementById("skAccountBtn");
  const accountMenu = document.getElementById("skAccountMenu");
  if (accountBtn && accountMenu) {
    accountBtn.addEventListener("click", (e) => {
      e.preventDefault();
      accountMenu.classList.toggle("open");
    });
    document.addEventListener("click", (e) => {
      if (!accountMenu.contains(e.target)) {
        accountMenu.classList.remove("open");
      }
    });
  }

  // 3. Password Show / Hide Toggle
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-toggle-password");
      const input = document.getElementById(targetId);
      if (!input) return;
      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      btn.textContent = isHidden ? "Hide" : "Show";
    });
  });

  // 4. Product Details Gallery Switcher
  const mainGalleryImg = document.getElementById("skMainProductImg");
  const thumbButtons = document.querySelectorAll(".sk-thumb-btn");
  if (mainGalleryImg && thumbButtons.length > 0) {
    thumbButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const src = btn.getAttribute("data-image-src");
        if (src) {
          mainGalleryImg.src = src;
          thumbButtons.forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
        }
      });
    });
  }

  // 5. Product Details Variant Selector (Size + Colour -> Exact Variant ID & Stock)
  const variantDataEl = document.getElementById("skVariantData");
  if (variantDataEl) {
    let variants = [];
    try {
      variants = JSON.parse(variantDataEl.textContent || "[]");
    } catch (_err) {
      variants = [];
    }

    const sizeBtns = document.querySelectorAll("[data-select-size]");
    const colorBtns = document.querySelectorAll("[data-select-color]");
    const variantInput = document.getElementById("skSelectedVariantId");
    const sizeInput = document.getElementById("skSelectedSize");
    const colorInput = document.getElementById("skSelectedColor");
    const stockBanner = document.getElementById("skStockStatusText");
    const qtyInput = document.getElementById("skQtyInput");
    const addToCartBtn = document.getElementById("skDetailAddBtn");

    let currentSize = sizeInput ? sizeInput.value : "";
    let currentColor = colorInput ? colorInput.value : "";

    function syncSelectedVariant() {
      if (!variants.length) return;
      let match = variants.find(
        (v) => v.size === currentSize && v.color === currentColor
      );
      if (!match) {
        match =
          variants.find((v) => v.size === currentSize) ||
          variants.find((v) => v.color === currentColor) ||
          variants[0];
        if (match) {
          currentSize = match.size;
          currentColor = match.color;
        }
      }

      sizeBtns.forEach((b) =>
        b.classList.toggle("active", b.getAttribute("data-select-size") === currentSize)
      );
      colorBtns.forEach((b) =>
        b.classList.toggle("active", b.getAttribute("data-select-color") === currentColor)
      );

      if (match) {
        if (variantInput) variantInput.value = match.id;
        if (sizeInput) sizeInput.value = match.size;
        if (colorInput) colorInput.value = match.color;

        const stock = Number(match.stock_quantity || 0);
        if (stockBanner) {
          if (stock > 5) {
            stockBanner.textContent = `In Stock (${stock} available) — SKU: ${match.sku}`;
            stockBanner.style.color = "#1f8b5b";
          } else if (stock > 0) {
            stockBanner.textContent = `Only ${stock} left in stock! — SKU: ${match.sku}`;
            stockBanner.style.color = "#c87a19";
          } else {
            stockBanner.textContent = "Currently Out of Stock for this combination";
            stockBanner.style.color = "#c63751";
          }
        }
        if (qtyInput) {
          qtyInput.max = Math.max(1, stock);
          if (Number(qtyInput.value) > stock && stock > 0) {
            qtyInput.value = stock;
          }
        }
        if (addToCartBtn) {
          addToCartBtn.disabled = stock <= 0;
          addToCartBtn.textContent = stock <= 0 ? "Out of Stock" : "Add to Cart";
        }
      }
    }

    sizeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        currentSize = btn.getAttribute("data-select-size");
        syncSelectedVariant();
      });
    });

    colorBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        currentColor = btn.getAttribute("data-select-color");
        syncSelectedVariant();
      });
    });

    syncSelectedVariant();
  }

  // 6. Auto-dismiss Flash Alerts after 6s
  document.querySelectorAll(".sk-alert-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.closest(".sk-alert")?.remove();
    });
  });

  // 7. Client-side Checkout Form Validation Feedback
  const checkoutForm = document.getElementById("skCheckoutForm");
  if (checkoutForm) {
    checkoutForm.addEventListener("submit", (e) => {
      const phone = checkoutForm.querySelector("[name='customer_phone']")?.value.trim() || "";
      const pin = checkoutForm.querySelector("[name='pin_code']")?.value.trim() || "";
      const digits = phone.replace(/\D/g, "");
      if (digits.length < 10 || digits.length > 13) {
        e.preventDefault();
        alert("Please enter a valid 10 to 13 digit phone number.");
        return;
      }
      if (!/^[0-9]{5,6}$/.test(pin)) {
        e.preventDefault();
        alert("Please enter a valid 5 or 6 digit PIN code.");
      }
    });
  }
});
