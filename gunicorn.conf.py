# Gunicorn lee este archivo solo al iniciar.
# La página pide unos 25 paneles a la vez; con un solo hilo hacían fila detrás de
# las consultas lentas. Con hilos se atienden en paralelo sin sumar memoria como
# lo harían más procesos (importa en el plan gratuito de Render).
workers = 1
threads = 8
timeout = 90
