"""Practice gRPC service for gRPC steps (local use only).

perfagent.practice.v1.Prices/GetPrice takes {"symbol": "AAA"} and answers {"symbol": "AAA", "price": 101.5}.
The symbol MISSING answers NOT_FOUND, so a test can practise an expected error status.
Server reflection is on, which is how k6 finds the method without a .proto file. With
reflection=False a test needs PRICES_PROTO (also served by the shop at /practice/prices.proto).

Needs the optional grpc packages: uv sync --group grpc
"""

from __future__ import annotations

import random

PACKAGE = "perfagent.practice.v1"
SERVICE = f"{PACKAGE}.Prices"
METHOD = f"/{SERVICE}/GetPrice"

# The same service as _descriptors() builds, written as a .proto file for tests without reflection.
PRICES_PROTO = """syntax = "proto3";

package perfagent.practice.v1;

// Practice prices: the symbol MISSING answers NOT_FOUND.
service Prices {
  rpc GetPrice (PriceRequest) returns (PriceReply);
}

message PriceRequest {
  string symbol = 1;
}

message PriceReply {
  string symbol = 1;
  double price = 2;
}
"""


def _descriptors():
    from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

    proto = descriptor_pb2.FileDescriptorProto(
        name="perfagent/practice/v1/prices.proto", package=PACKAGE, syntax="proto3"
    )
    request = proto.message_type.add(name="PriceRequest")
    request.field.add(name="symbol", number=1, type=9, label=1)  # string
    reply = proto.message_type.add(name="PriceReply")
    reply.field.add(name="symbol", number=1, type=9, label=1)  # string
    reply.field.add(name="price", number=2, type=1, label=1)  # double
    service = proto.service.add(name="Prices")
    service.method.add(name="GetPrice", input_type=f".{PACKAGE}.PriceRequest", output_type=f".{PACKAGE}.PriceReply")
    pool = descriptor_pool.DescriptorPool()
    pool.Add(proto)
    request_cls = message_factory.GetMessageClass(pool.FindMessageTypeByName(f"{PACKAGE}.PriceRequest"))
    reply_cls = message_factory.GetMessageClass(pool.FindMessageTypeByName(f"{PACKAGE}.PriceReply"))
    return pool, request_cls, reply_cls


REFLECTION_V1 = "grpc.reflection.v1.ServerReflection"


def _reflection_handlers(pool) -> tuple:
    """Server reflection under both names: v1 (what current k6 asks for) and v1alpha (older clients).

    grpcio-reflection only registers v1alpha; the two use the same messages, so one servicer answers both."""
    import grpc
    from grpc_reflection.v1alpha import reflection, reflection_pb2

    # List only the Prices service: k6 looks up every listed service, and this pool describes only Prices.
    servicer = reflection.ReflectionServicer((SERVICE,), pool=pool)
    method = grpc.stream_stream_rpc_method_handler(
        servicer.ServerReflectionInfo,
        request_deserializer=reflection_pb2.ServerReflectionRequest.FromString,
        response_serializer=reflection_pb2.ServerReflectionResponse.SerializeToString,
    )
    return tuple(
        grpc.method_handlers_generic_handler(name, {"ServerReflectionInfo": method})
        for name in (reflection.SERVICE_NAME, REFLECTION_V1)
    )


def build_server(port: int, host: str = "127.0.0.1", *, reflection: bool = True):
    """A started-ready grpc.Server on host:port (port 0 picks a free one). Returns (server, port)."""
    from concurrent import futures

    import grpc

    pool, request_cls, reply_cls = _descriptors()
    rng = random.Random()

    def get_price(request, context):
        symbol = request.symbol or "AAA"
        if symbol == "MISSING":
            context.abort(grpc.StatusCode.NOT_FOUND, "No price for this symbol.")
        return reply_cls(symbol=symbol, price=round(rng.uniform(90, 110), 2))

    handler = grpc.method_handlers_generic_handler(
        SERVICE,
        {
            "GetPrice": grpc.unary_unary_rpc_method_handler(
                get_price,
                request_deserializer=request_cls.FromString,
                response_serializer=reply_cls.SerializeToString,
            )
        },
    )
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=8))
    server.add_generic_rpc_handlers((handler,))
    if reflection:
        server.add_generic_rpc_handlers(_reflection_handlers(pool))
    bound = server.add_insecure_port(f"{host}:{port}")
    if not bound:
        raise OSError(f"Could not listen on {host}:{port}.")
    return server, bound


__all__ = ["METHOD", "PRICES_PROTO", "SERVICE", "build_server"]
