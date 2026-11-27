import Swal from "sweetalert2";

export function notifyError(message) {
    return Swal.fire({
        icon: "error",
        title: "Não foi possível concluir a operação",
        text: message,
        confirmButtonText: "Fechar",
        confirmButtonColor: "#183b65"
    });
}

export function notifyInfo(message) {
    return Swal.fire({
        toast: true,
        position: "top-end",
        icon: "info",
        title: message,
        showConfirmButton: false,
        timer: 3000,
        timerProgressBar: true
    });
}
