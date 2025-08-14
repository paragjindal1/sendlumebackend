from flask import Blueprint, request, jsonify


def create_api_blueprint(saas_manager, node_send_email_func=None):
    """Create API blueprint and bind routes that use the given saas_manager.

    node_send_email_func: optional callable(payload: dict) -> dict to forward email sending
    to an external Node API. If None, will use saas_manager.send_composed_email.
    """
    bp = Blueprint('api', __name__)

    @bp.route('/api/user/<user_id>/compose-email', methods=['POST'])
    def compose_email(user_id):
        data = request.get_json()

        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400

        prompt = data.get('prompt', '')
        recipient_email = data.get('recipient_email', '')  # Single email (legacy)
        csv_data = data.get('csv_data', '')  # CSV content for batch emails
        subject = data.get('subject', '')
        pdf_content = data.get('pdf_content', '')
        email_template_context = data.get('email_template_context', '')
        batch_size = data.get('batch_size', 12)
        refresh_writing_style = bool(data.get('refresh_writing_style', False))

        if not prompt:
            return jsonify({
                "success": False,
                "error": "prompt is required"
            }), 400

        # CSV batch path
        if csv_data:
            if not csv_data.strip():
                return jsonify({
                    "success": False,
                    "error": "CSV data is required for batch emails"
                }), 400

            result = saas_manager.process_csv_and_send_batch_emails(
                user_id=user_id,
                prompt=prompt,
                csv_data=csv_data,
                subject=subject,
                pdf_content=pdf_content,
                email_template_context=email_template_context,
                batch_size=batch_size,
                refresh_writing_style=refresh_writing_style
            )
            # Also persist analysis if available
            try:
                from app import node_save_analysis
                if result and isinstance(result, dict) and result.get("analysis"):
                    node_save_analysis(user_id, result["analysis"])
            except Exception:
                pass
            return jsonify(result)

        # Single email path
        if not recipient_email:
            return jsonify({
                "success": False,
                "error": "recipient_email is required for single email"
            }), 400

        # Strict: do NOT auto-prepend Notion content here; selection will be done by embeddings
        notion_content = ""

        result = saas_manager.compose_personalized_email(
            user_id=user_id,
            prompt=prompt,
            recipient_email=recipient_email,
            subject=subject,
            pdf_content=pdf_content,
            email_template_context=email_template_context,
            notion_content=notion_content,
            refresh_writing_style=refresh_writing_style
        )
        return jsonify(result)

    @bp.route('/api/user/<user_id>/send-batch-emails', methods=['POST'])
    def send_batch_emails(user_id):
        data = request.get_json()

        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400

        prompt = data.get('prompt', '')
        csv_data = data.get('csv_data', '')
        subject = data.get('subject', '')
        pdf_content = data.get('pdf_content', '')
        email_template_context = data.get('email_template_context', '')
        batch_size = data.get('batch_size', 12)

        # Strict: do NOT auto-prepend Notion content; embeddings will pick relevant chunks
        notion_content = ""

        if not csv_data:
            return jsonify({
                "success": False,
                "error": "csv_data is required for batch emails"
            }), 400

        result = saas_manager.process_csv_and_send_batch_emails(
            user_id=user_id,
            prompt=prompt,
            csv_data=csv_data,
            subject=subject,
            pdf_content=pdf_content,
            email_template_context=email_template_context,
            batch_size=batch_size,
            notion_content=notion_content
        )
        # Optionally persist any computed analysis
        try:
            from app import node_save_analysis
            if result and isinstance(result, dict) and result.get("analysis"):
                node_save_analysis(user_id, result["analysis"])
        except Exception:
            pass
        return jsonify(result)

    @bp.route('/api/user/<user_id>/validate-csv', methods=['POST'])
    def validate_csv(user_id):
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400

        csv_data = data.get('csv_data', '')
        if not csv_data:
            return jsonify({
                "success": False,
                "error": "csv_data is required"
            }), 400

        validation_result = saas_manager.validate_csv_format(csv_data)
        return jsonify({
            "success": True,
            "validation": validation_result
        })

    @bp.route('/api/user/<user_id>/send-email', methods=['POST'])
    def send_email(user_id):
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Email data required"
            }), 400

        if node_send_email_func is not None:
            try:
                payload = {
                    "recipient_email": data.get("recipient_email"),
                    "subject": data.get("subject"),
                    "body": data.get("body"),
                    "html_body": data.get("html_body"),
                    "user_id": user_id,
                    # Optional: pass through a provider override
                    "provider": data.get("provider"),
                }
                node_res = node_send_email_func(payload)
                return jsonify({"success": True, "node": node_res})
            except Exception as e:
                return jsonify({"success": False, "error": str(e)}), 502

        result = saas_manager.send_composed_email(user_id, data)
        return jsonify(result)

    return bp


