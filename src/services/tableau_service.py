
import os
from dash import html
import enum
import requests
import jwt, datetime, uuid
from typing import Optional
from flask import current_app
import time

class TableauServiceEndpoints(enum.Enum):
    URL_RIESGOS_ACTUAL = ("Informesderiesgos_Actual_03","InformesderiesgosActual")
    URL_RIESGOS_HISTORICO = ("Informesderiesgos-Historico_17684127972540","eh02")
    URL_FINANZAS =  ("Informesdefinanzas_02_17726417923200", "Informesdefinanzas")
    URL_ALERTAS = ("Alertasderiesgos_01", "Alertasderiesgos")
    

class TableauService():

    def __init__(self):


        self.username_mail = os.getenv("TABLEAU_USER", "")
        self.base_url = os.getenv("TABLEAU_BASE_URL", "")
        self.site = os.getenv("TABLEAU_SITE", "")

        self.app_client_id = os.getenv("TABLEAU_ID_CLIENTE", "")
        self.app_secret = os.getenv("TABLEAU_SECRET", "")
        self.app_secret_id = os.getenv("TABLEAU_SECRET_ID", "")

        self._validate_config()


    def _validate_config(self) -> None:

        current_app.logger.info("Validating Tableau configuration")

        missing = [
            name for name, value in {
                "TABLEAU_USER": self.username_mail,
                "TABLEAU_BASE_URL": self.base_url,
                "TABLEAU_SITE": self.site,
                "CONNECTED_APP_CLIENT_ID": self.app_client_id,
                "CONNECTED_APP_SECRET": self.app_secret,
                "CONNECTED_APP_SECRET_ID": self.app_secret_id
            }.items() if not value
        ]
        if missing:
            raise Exception(f"Missing params {missing} for Tableau configuration in pod!")
        
        current_app.logger.info("Tableau configuration successfully validated")

        return


    def generate_tableau_jwt(self) -> Optional[str]:
        current_app.logger.info("[INFO] Generating JWT for Tableau interaction...")
        try:
            payload = {
                "iss": self.app_client_id,
                "sub": self.username_mail,
                "aud": "tableau",
                "exp": int(time.time()) + 300,
                "jti": str(uuid.uuid4()),
                "site": "selfbank",
                "scp": ["tableau:views:embed"],
                "https://tableau.com/groups": ["SGR Viewers"]
            }

            headers = {
                "kid": self.app_secret_id,
            }

            token = jwt.encode(payload, self.app_secret, algorithm="HS256", headers=headers)
            
            current_app.logger.info("JWT generated successfully.")
            return token

        except jwt.PyJWTError as e:
            current_app.logger.error(f"JWT encoding failed: {e}")
        except Exception as e:
            current_app.logger.error(f"Unexpected error during JWT generation: {e}")

        return None

    def get_endpoint_uri(self, target_path_type: "TableauServiceEndpoints") -> str:
        current_app.logger.info(f"Generating URI for Tableau view '{target_path_type.name}'...")

        try:
            workbook, view = target_path_type.value
            final_url = f"https://10ay.online.tableau.com/t/{self.site}/views/{workbook}/{view}"
  
            current_app.logger.info(f"Generated Tableau URI: {final_url}")
            return final_url

        except Exception as e:
            current_app.logger.error(f"Failed to generate Tableau URI: {e}")
            raise RuntimeError(f"Could not generate Tableau URI for {target_path_type.name}") from e


    def serve_layout(self, target_path_type):

        current_app.logger.info(
            f"Preparing Tableau component for '{target_path_type.name}'..."
        )

        tableau_jwt = self.generate_tableau_jwt()
        if tableau_jwt is None:
            raise RuntimeError("JWT generation failed. Cannot render Tableau dashboard.")

        base_url = self.get_endpoint_uri(target_path_type=target_path_type)

        return html.Div(
            [
                html.Div(
                    id=f"tableau-viz-container-{target_path_type.name}",
                    **{
                        "data-src": base_url,
                        "data-token": tableau_jwt
                    },
                    style={"width": "100%", "height": "900px"}
                )
            ],
            style={"width": "100%"}
        )