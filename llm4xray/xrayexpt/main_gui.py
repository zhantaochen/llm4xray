import panel as pn
from .gui import create_app

# Run the app
if __name__ == "__main__":
    app = create_app()
    app.servable()
    pn.serve(app)
    # For inline Jupyter display use: app.show()
    # For a standalone server use: app.servable(); pn.serve(app)