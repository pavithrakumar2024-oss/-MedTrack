
// Delete confirmation
function confirmDelete() {

    return confirm(
        "Are you sure you want to delete this medicine?"
    );

}

// Automatically hide success messages
document.addEventListener("DOMContentLoaded", function() {

    const alerts = document.querySelectorAll(".alert");

    alerts.forEach(function(alert) {

        setTimeout(function() {

            alert.classList.remove("show");

            setTimeout(function() {
                alert.remove();
            }, 500);

        }, 3000);

    });

});
