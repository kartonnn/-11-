// Добавьте в конец файла
function setupAdminFeatures() {
    // Кнопки удаления сообщений
    document.querySelectorAll('.message').forEach(msg => {
        msg.addEventListener('dblclick', function() {
            if (confirm('Удалить это сообщение?')) {
                const messageId = this.dataset.messageId;
                socket.emit('delete_message', {
                    room: currentRoom,
                    message_id: messageId
                });
            }
        });
    });
}


// Вызывайте эту функцию при загрузке чата