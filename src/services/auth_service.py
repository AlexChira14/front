import os
from flask import redirect, url_for, session, request
from authlib.integrations.flask_client import OAuth
from flask import request, session, url_for, current_app
from urllib.parse import urlparse
from datetime import timedelta


from typing import List, Dict, Any
from src.utils.roles.role_resolver import resolve_roles_from_groups


def validate_public_input_ids(body_inputs: List[Dict[str, Any]]) -> bool:
    public_dash_update_component_body_params = [
        "url",
        'data-dropdowns-options',
        '_pages_location', 
        'cliente-actualizado',
        'azure-login-btn'
    ]
    try:
        validated = all(param.get("id") in public_dash_update_component_body_params for param in body_inputs)
        current_app.logger.info(f"Checkin params of _dash_update_componenet to validate if its public: {body_inputs}. Result = {validated}")
        return validated
    except (TypeError, KeyError) as e: 
        current_app.logger.error(f"Exception validating params of _dash_update_componenet endpoint: {e}")
        return False
    except Exception as e: 
        current_app.logger.error(f"Other exception raised validating params of _dash_update_componenet endpoint: {e}")
        return False



def configure_server_auth(server, app):

    """

    Method to set auth using SSO Azure AD approach

    """

    server.logger.info("Setting SSO configuration for Dash server")

    server.secret_key = os.environ.get("FLASK_SECRET_KEY")
    server.config.update(
        SESSION_COOKIE_SECURE=True,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=60)
    )


    server.logger.info("Setting oauth for SSO auth process")
    oauth = OAuth(server)
    oauth.register(
        name="oidc",
        client_id=os.environ["AZURE_CLIENT_ID"],
        client_secret=os.environ["AZURE_CLIENT_SECRET"],
        server_metadata_url=os.environ["AZURE_OPENID_METADATA"],
        client_kwargs={"scope": "openid profile email"}
    )


    @server.route("/login")
    def login():
        current_app.logger.info("Accessing login url")
        redirect_uri = url_for("auth_callback", _external=True)

        redirect_uri_harmony = os.environ.get("HARMONY_REDIRECT_URI", "")
        redirect_uri_internal = os.environ.get("INTERNAL_REDIRECT_URI", "")

        if(redirect_uri_harmony == "" or redirect_uri_internal == ""):
            current_app.logger.error(f"Undefined redirect url for harmony or internal site in .env . Vars are {redirect_uri_harmony} and {redirect_uri_internal}")
        

        base_host_harmony = urlparse(redirect_uri_harmony).netloc
        base_host_internal = urlparse(redirect_uri_internal).netloc
        
        base_url = session.get("base_url", "/")
        parsed_base_url = urlparse(base_url).netloc 

        if parsed_base_url == base_host_harmony:
            redirect_uri = redirect_uri_harmony
        elif parsed_base_url == base_host_internal:
            redirect_uri = redirect_uri_internal
        else:
            raise Exception(f"Current host {parsed_base_url} does not match either {base_host_harmony} or {base_host_internal}")
        
        current_app.logger.info(f"Setting oauth redirect uri to {redirect_uri}")
        
        return oauth.oidc.authorize_redirect(redirect_uri = redirect_uri)

    @server.route("/auth/callback")
    def auth_callback():

        current_app.logger.info("Calling auth callback endpoint")
        token = oauth.oidc.authorize_access_token()
        user_info = token.get("userinfo")


        if not user_info:
            user_info = token.get("id_token")
            current_app.logger.info(f"Not user info token found")

        
        current_app.logger.info("Setting session info after successful login")
        user_email = user_info.get("email")
        user_name = user_info.get("name")
        user_sub = user_info.get("sub")
        user_groups = user_info.get("groups", []) or []
        try:
            user_roles = resolve_roles_from_groups(user_groups)
        except Exception as e:
            current_app.logger.error(f"Failed setting user roles: {e}")
            user_roles = []


        session["user"] = {
        "sub": user_sub,
        "email": user_email,
        "name": user_name,
        "type": "default",
        "roles": user_roles,
        "groups": user_groups, 
        }

        current_app.logger.info("Redirecting to /inicio endpoint after login")

        return redirect("/inicio")

    @server.route("/logout")
    def logout():
        current_app.logger.info("Accessing logout endpoint")
        session.clear()
        return redirect("/")


    # --------------------
    # Global Auth Guard
    # --------------------

    @server.before_request
    def protect_routes():

        current_app.logger.info(f"Accessing request path {request.path}")


        public_prefixes = (
            "/auth/callback",
            "/logout",
            "/login",
            "/static",
            "/assets",
            "/_dash-layout",
            "/_dash-dependencies",
            "/_favicon.ico",
            "/_dash-component-suites",
            "/_dash-renderer",
            "/favicon.ico"
        )
        
        if current_app.config.get("SKIP_SSO", False) == True:
            current_app.logger.info(f"Accessing path after SSO skip")
            return
        
        elif request.path == "/":
            current_app.logger.info(f"Accessing base endpoint")
            return
    
        elif request.path.startswith(tuple(public_prefixes)):
            try:
                if(request.path == "/_dash-update-component"):
                    current_app.logger.info(f"Request for the public route {request.path} are {request.get_json(silent=True).get('inputs')}")
            except Exception as e:
                current_app.logger.error(f"Error accessing petition: {e}")
            return

        elif "user" in session:
            current_app.logger.info(f"Redirecting to view: user is already auth")
            return 

        # Allows the use of the _dash-update-component if is auth or is clicking login button
        elif request.path == "/_dash-update-component":
            body = request.get_json(silent=True)

            if body and body.get("inputs"):
                validated = validate_public_input_ids(body.get("inputs"))
                if(validated):
                    return

                elif "user" not in session:
                    return redirect("/")
                
            return  
        
        elif "user" not in session:
            current_app.logger.info(f"Redirecting to SSO view")
            return redirect("/")
        
        return 

