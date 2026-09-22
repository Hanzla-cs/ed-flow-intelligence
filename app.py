from dash import Dash, html

app = Dash(__name__)
app.layout = html.Main([html.H1('ED Flow Intelligence'), html.P('Environment check')])
server = app.server

if __name__ == '__main__':
    from waitress import serve
    serve(server, host='127.0.0.1', port=8050)
